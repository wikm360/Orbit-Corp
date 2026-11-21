"""Merge duplicate vr_sites: the same physical project under two spellings («شماره 4،3و8» vs «شماره ، 4 3 و 8»)
splits every weekly total in two. The pipeline dedupes by site_key since migration 0032, but sites created before
that stay split — this tool folds the old duplicates into one keeper.

Finds duplicate groups (same company + same site_key), keeps the site with the most lines (kind_confirmed and age
as tie-breakers), moves vr_lines / vr_results / vr_conversions / vr_item_rules / vr_expense_rows over, deletes the
now-empty duplicate, and prints the reports that need a `recompute` (results rows that collided were dropped; the
keeper's rows win). Reports keep their published snapshots untouched — only live reports change after recompute.

    python scripts/merge_duplicate_sites.py            # dry run: shows the plan, changes nothing
    python scripts/merge_duplicate_sites.py --apply    # performs the merge in one transaction per group
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select, update  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.features.volume_report.extraction.normalize import site_key  # noqa: E402
from app.features.volume_report.models import (  # noqa: E402
    Company, Conversion, ExpenseRow, ItemRule, Line, Report, ReportStatus, Result, Site,
)


async def _table_names(db) -> set[str]:
    """The analytics tables only exist once migration 0034 ran; the tool must work on older databases too."""

    def _inspect(sync_conn):
        from sqlalchemy import inspect

        return set(inspect(sync_conn).get_table_names())

    async with db.bind.connect() as conn:
        return await conn.run_sync(_inspect)


async def find_groups(db) -> list[tuple[Company, list[Site]]]:
    sites = (await db.execute(select(Site).order_by(Site.company_id, Site.created_at))).scalars().all()
    companies = {c.id: c for c in (await db.execute(select(Company))).scalars().all()}
    groups: dict[tuple, list[Site]] = {}
    for site in sites:
        groups.setdefault((site.company_id, site_key(site.name_norm)), []).append(site)
    return [
        (companies[company_id], sites_)
        for (company_id, _key), sites_ in sorted(groups.items())
        if len(sites_) > 1
    ]


async def line_counts(db, site_ids: list) -> dict:
    rows = (await db.execute(
        select(Line.site_id, Line.id).where(Line.site_id.in_(site_ids))
    )).all()
    counts: dict = {}
    for site_id, _line_id in rows:
        counts[site_id] = counts.get(site_id, 0) + 1
    return counts


async def merge_group(db, keeper: Site, duplicates: list[Site], has_expense: bool = True) -> tuple[list, list]:
    """Moves everything to the keeper, deletes the duplicates. vr_results is derived from vr_lines, so the
    duplicates' rows are dropped wholesale and rebuilt by the recompute each affected report needs next.
    Returns (report ids to recompute, skipped duplicates with a reason)."""
    moved_reports: list = []
    skipped: list[str] = []
    for dup in duplicates:
        report_ids = (await db.execute(
            select(Report.id).join(Line, Line.report_file_id == Report.id).where(Line.site_id == dup.id).distinct()
        )).scalars().all()
        published = (await db.execute(
            select(Report.id).where(Report.id.in_(report_ids), Report.status == ReportStatus.PUBLISHED)
        )).scalars().all()
        if published:
            skipped.append(f"«{dup.name}» skipped: {len(published)} published report(s) reference it — unpublish/reopen first")
            continue
        moved_reports.extend(report_ids)
        await db.execute(delete(Result).where(Result.site_id == dup.id))
        await db.execute(update(Line).where(Line.site_id == dup.id).values(site_id=keeper.id))
        if has_expense:
            await db.execute(update(ExpenseRow).where(ExpenseRow.site_id == dup.id).values(site_id=keeper.id))
        await db.execute(update(Conversion).where(Conversion.site_id == dup.id).values(site_id=keeper.id))
        await db.execute(update(ItemRule).where(ItemRule.site_id == dup.id).values(site_id=keeper.id))
        await db.execute(delete(Site).where(Site.id == dup.id))
    if not keeper.kind_confirmed and any(d.kind_confirmed for d in duplicates):
        await db.execute(update(Site).where(Site.id == keeper.id).values(kind_confirmed=True))
    return sorted(set(moved_reports)), skipped


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="perform the merge (default: dry run)")
    args = parser.parse_args()
    async with async_session_factory() as db:
        has_expense = "vr_expense_rows" in await _table_names(db)
        groups = await find_groups(db)
        if not groups:
            print("No duplicate sites found.")
            return 0
        total_reports: set = set()
        for company, sites in groups:
            counts = await line_counts(db, [s.id for s in sites])
            ordered = sorted(sites, key=lambda s: (-counts.get(s.id, 0), not s.kind_confirmed, s.created_at))
            keeper, duplicates = ordered[0], ordered[1:]
            print(f"company «{company.name}»: keep «{keeper.name}» ({counts.get(keeper.id, 0)} lines)")
            for dup in duplicates:
                print(f"  ← merge «{dup.name}» ({counts.get(dup.id, 0)} lines)")
            if args.apply:
                async with db.begin_nested():
                    moved, skipped = await merge_group(db, keeper, duplicates, has_expense)
                total_reports.update(moved)
                for message in skipped:
                    print(f"  ⚠ {message}")
        if args.apply:
            await db.commit()
            if total_reports:
                print("\nNow run POST /volume-reports/{id}/recompute for these report ids:")
                for report_id in sorted(total_reports):
                    print(f"  {report_id}")
            print("Done.")
        else:
            print("\nDry run — nothing changed. Re-run with --apply to merge.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
