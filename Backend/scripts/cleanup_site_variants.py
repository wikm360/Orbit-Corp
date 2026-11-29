"""Fold per-week variant sites into one site per project, and drop empty variant duplicates.

Companies decorate the same project differently every week ("… 1405/08/25 لغایت", "… در هفته اول آذر",
"… ( 1 - 10 آبان ماه )", "HEC800" vs "800 HEC"), and each spelling became its own vr_site. This tool
groups the sites of one company by a decoration-free canonical key and, per group, keeps one site
(clean-named first, then most lines) and folds the rest into it — plus deletes empty sites whose
canonical name matches a live site (a week-late duplicate nobody ever filled). Sites of a distinct
project that just has no lines yet are NOT touched, and neither are published reports (their
snapshots stay as they were; merge_group skips them).

Human-approved pairs that generic rules cannot detect (e.g. a contract-qualifier suffix like
"با اعمال ضریب تعدیل سه ماهه دوم") are passed explicitly and remembered nowhere:

    python scripts/cleanup_site_variants.py                        # dry run (default)
    python scripts/cleanup_site_variants.py --apply                # apply groups + empty deletion
    python scripts/cleanup_site_variants.py --apply \
        --merge <keeper_id> <dup_id> --rename <site_id> "نام تمیز"  # explicit human decisions

After --apply, run POST /volume-reports/{id}/recompute for the report ids it prints.
"""

import argparse
import asyncio
import re
import sys
import uuid
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select, update  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.features.volume_report.extraction.income_parser import canonical_site_name as canonical  # noqa: E402
from app.features.volume_report.extraction.normalize import base_site_key, site_key  # noqa: E402
from app.features.volume_report.models import (  # noqa: E402
    Company, Conversion, ItemRule, Line, Report, ReportFile, Result, Site,
)
from scripts.merge_duplicate_sites import _table_names, merge_group  # noqa: E402

async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="apply merges/renames/deletions (default: dry run)")
    parser.add_argument("--merge", nargs=2, action="append", default=[], metavar=("KEEPER_ID", "DUP_ID"),
                        help="human-approved pair generic rules cannot detect (repeatable)")
    parser.add_argument("--rename", nargs=2, action="append", default=[], metavar=("SITE_ID", "NEW_NAME"),
                        help="rename a site (repeatable)")
    parser.add_argument("--delete", action="append", default=[], metavar="SITE_ID",
                        help="delete one explicitly chosen empty site (repeatable)")
    args = parser.parse_args()

    n_merges = n_renames = n_deletions = 0
    total_reports: set = set()
    async with async_session_factory() as db:
        has_expense = "vr_expense_rows" in await _table_names(db)
        companies = (await db.execute(select(Company).order_by(Company.name))).scalars().all()
        for company in companies:
            sites = (await db.execute(select(Site).where(Site.company_id == company.id))).scalars().all()
            if not sites:
                continue
            counts: dict = defaultdict(int)
            report_of: dict = {}
            rows = (await db.execute(
                select(Line.site_id, ReportFile.report_id)
                .join(ReportFile, ReportFile.id == Line.report_file_id)
                .where(Line.site_id.in_([s.id for s in sites])))).all()
            for sid, rid in rows:
                counts[sid] += 1
                report_of[sid] = rid
            labels = {}
            for rid in set(filter(None, report_of.values())):
                report = await db.get(Report, rid)
                if report:
                    labels[rid] = report.period_label
            live = [s for s in sites if counts.get(s.id, 0) > 0]
            empties = [s for s in sites if counts.get(s.id, 0) == 0]

            company_lines: list[str] = []

            # 1) fold groups whose decoration-free key agrees (the same project, week after week)
            groups: dict[str, list[Site]] = defaultdict(list)
            for s in live:
                groups[site_key(canonical(s.name_norm))].append(s)
            # 1b) word-order twins with exactly one counterpart ("800 HEC" / "HEC 800") fold together
            by_tokens: dict[frozenset, list[str]] = defaultdict(list)
            for key, members in groups.items():
                by_tokens[frozenset(site_key(canonical(members[0].name_norm)))].append(key)
            for toks, keys in by_tokens.items():
                if len(keys) == 2:
                    short, long_ = sorted(keys, key=len)
                    groups[short].extend(groups.pop(long_))
            for members in sorted(groups.values(), key=lambda g: -sum(counts.get(s.id, 0) for s in g)):
                members = sorted(members, key=lambda s: (
                    canonical(s.name_norm) != normalize_text(s.name),  # a clean-named site keeps the name
                    -counts.get(s.id, 0), not s.kind_confirmed, s.created_at))
                keeper, dups = members[0], members[1:]
                if not dups:
                    continue
                keep_canon = canonical(keeper.name_norm)
                company_lines.append(f"● «{keep_canon}»  ({sum(counts.get(s.id, 0) for s in members)} خط)")
                pending_rename = None
                if normalize_text(keeper.name) != keep_canon:
                    pending_rename = keep_canon
                    company_lines.append(f"   ✎ تغییر نام نگه‌دارنده: «{keeper.name}» → «{keep_canon}»")
                for s in dups:
                    last = labels.get(report_of.get(s.id), "—")
                    company_lines.append(f"   ↳ ادغام: «{s.name}» ({counts.get(s.id, 0)} خط · {last})")
                if args.apply:
                    async with db.begin_nested():
                        moved, skipped = await merge_group(db, keeper, dups, has_expense)
                    total_reports.update(moved)
                    for message in skipped:
                        company_lines.append(f"   ⚠ {message}")
                    if pending_rename:
                        keeper.name, keeper.name_norm = pending_rename, normalize_text(pending_rename)
                n_merges += len(dups)
                n_renames += bool(pending_rename)

            # 2) empty sites that are just a week-late spelling of a live site get dropped; a project that
            #    simply has no lines yet keeps its site (it is the match target of future reports)
            live_keys = {site_key(canonical(s.name_norm)) for s in live}
            live_bases = {base_site_key(canonical(s.name_norm)) for s in live}
            for s in empties:
                key, base = site_key(canonical(s.name_norm)), base_site_key(canonical(s.name_norm))
                if key in live_keys or base in live_bases:
                    company_lines.append(f"   [خالی/واریانت] حذف: «{s.name}»")
                    if args.apply:
                        await db.execute(delete(Result).where(Result.site_id == s.id))
                        await db.execute(update(ItemRule).where(ItemRule.site_id == s.id).values(site_id=None))
                        await db.execute(update(Conversion).where(Conversion.site_id == s.id).values(site_id=None))
                        await db.execute(delete(Site).where(Site.id == s.id))
                    n_deletions += 1

            if company_lines:
                print(f"\n■ {company.name}")
                print("\n".join(company_lines))

        # 3) explicit human decisions (e.g. contract-qualifier suffixes no rule should guess)
        for keeper_id, dup_id in args.merge:
            keeper = await db.get(Site, uuid.UUID(keeper_id))
            dup = await db.get(Site, uuid.UUID(dup_id))
            if keeper is None or dup is None:
                print(f"⚠ --merge: سایت {keeper_id if keeper is None else dup_id} پیدا نشد")
                continue
            print(f"■ ادغام صریح: «{dup.name}» → «{keeper.name}»")
            async with db.begin_nested():
                moved, skipped = await merge_group(db, keeper, [dup], has_expense)
            total_reports.update(moved)
            if args.apply:
                n_merges += 1
        for site_id, new_name in args.rename:
            site_ = await db.get(Site, uuid.UUID(site_id))
            if site_ is None:
                print(f"⚠ --rename: سایت {site_id} پیدا نشد")
                continue
            print(f"■ تغییر نام: «{site_.name}» → «{new_name}»")
            if args.apply:
                site_.name, site_.name_norm = new_name, normalize_text(new_name)
                n_renames += 1
        for site_id in args.delete:
            site_ = await db.get(Site, uuid.UUID(site_id))
            if site_ is None:
                print(f"⚠ --delete: سایت {site_id} پیدا نشد")
                continue
            has_lines = (await db.execute(select(Line.id).where(Line.site_id == site_.id).limit(1))).scalar_one_or_none()
            if has_lines is not None:
                print(f"⚠ --delete: «{site_.name}» خط دارد؛ حذف از این راه مجاز نیست")
                continue
            print(f"■ حذف صریح: «{site_.name}»")
            if args.apply:
                await db.execute(delete(Result).where(Result.site_id == site_.id))
                await db.execute(update(ItemRule).where(ItemRule.site_id == site_.id).values(site_id=None))
                await db.execute(update(Conversion).where(Conversion.site_id == site_.id).values(site_id=None))
                await db.execute(delete(Site).where(Site.id == site_.id))
                n_deletions += 1

        if args.apply:
            await db.commit()

    if args.apply:
        print(f"\nاعمال شد: {n_merges} ادغام، {n_renames} تغییر نام، {n_deletions} حذف سایت خالی")
        if total_reports:
            print("\nحالا برای این گزارش‌ها recompute بزن (UI یا POST /volume-reports/{id}/recompute):")
            for rid in sorted(total_reports):
                print(f"  {rid}")
    else:
        print(f"\nDry run — {n_merges} ادغام، {n_deletions} حذف پیشنهاد شد. اجرای واقعی: --apply")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
