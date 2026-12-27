"""The report job: Probe -> Parse -> Annotate -> Hard rules -> Memory -> Resolve/Convert/Aggregate -> status.
Runs in the volume-report RQ worker (never in an API handler); file parsing happens in a thread."""

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_factory, engine
from app.features.documents.models import Document
from app.features.volume_report import activity, questions, service
from app.features.volume_report.agent import runner as agent_runner
from app.features.volume_report.extraction.income_parser import canonical_site_name
from app.features.volume_report.extraction.normalize import base_site_key, group_key, site_key
from app.features.volume_report.extraction.runner import extract_file
from app.features.volume_report.models import (
    Classification, ClassificationSource, Company, Decision, Dimension, Disposition, EvmRow, ExcludeReason, IncomeTotal, PvPlanRow, FileStatus, Item, Line,
    Question, QuestionStatus, Report, ReportFile, ReportStatus, Role, Site, SiteKind,
)
from app.features.volume_report.seed import ensure_seeded
from app.features.usage.service import usage_scope
from app.providers.llm_provider import get_vr_llm_provider

logger = logging.getLogger(__name__)

STEPS = ["parse", "classify", "compute"]

_CLASSIFY_LABELS = [
    ("memory_exact", "با حافظه‌ی تصمیم‌ها تعیین شد"), ("hard_exclusion", "با قاعده‌ی قطعی حذف شد"), ("nonphysical_unit", "غیرفیزیکی (واحد مقطوع/ساعت)"),
    ("awaiting_classification", "در انتظار بررسی هوشمند"), ("memory_item_inactive", "با آیتم غیرفعال در حافظه"),
]


def carried_keys(before: list[tuple], after: list[tuple], wanted: set[str]) -> dict[str, str]:
    """{old group key: new group key} for human-decided rows whose description is read differently on this run (a group key
    hashes the description, so a better reading would silently drop the decision). Rows are (file id, sheet, quantity,
    group key); a key moves only when the quantity names exactly one group on that sheet, both before and after."""
    def by_place(rows):
        places: dict[tuple, set[str]] = {}
        for file_id, sheet, quantity, key in rows:
            places.setdefault((file_id, sheet, quantity), set()).add(key)
        return places

    old, new = by_place(before), by_place(after)
    present = {row[3] for row in after}
    targets: dict[str, set[str]] = {}
    for place, keys in old.items():
        key = next(iter(keys))
        if len(keys) == 1 and key in wanted and key not in present and len(new.get(place, ())) == 1:
            targets.setdefault(key, set()).update(new[place])
    return {key: next(iter(found)) for key, found in targets.items() if len(found) == 1}


async def _progress(db: AsyncSession, report: Report, step: str, done: int, total: int, message: str = "") -> None:
    report.progress = {"step": step, "done": done, "total": total, "message": message}
    await db.commit()


def match_site(sites: list[Site], name_norm: str) -> tuple[Site | None, str, float]:
    """(site, method, score): the ladder a run walks for every sheet, shared with the review-ahead preview so a
    suggestion can never disagree with what the run would decide on its own. Each step must yield exactly one
    candidate — two genuinely different projects can never fold:
      exact    same site_key ("4 3و8" = "4 3 و 8")
      paren    parens-stripped key (the raw name carried a "…" the other spelling lacks)
      canonical  decoration-free key ("… 1405/08/25 لغایت" / "… در هفته اول آذر" = last week's site, re-spelled)
      prefix   the site's key is a leading chunk of the extracted key ("معدن دولومیت دایا اطلس نصر" = «معدن دولومیت»
               plus the partner); ≥10 chars so "سد 5" can never prefix-swallow "سد 5 مجتمع طلای موته"
    """
    key = site_key(name_norm)
    name_words = set(name_norm.split())

    def _score(s: Site) -> float:
        words = set(s.name_norm.split())
        union = name_words | words
        return round(len(name_words & words) / len(union), 2) if union else 0.0

    def _best(hits: list[Site]) -> Site | None:
        return sorted(hits, key=lambda s: (not s.kind_confirmed, s.created_at))[0] if len(hits) == 1 else None

    hits = [s for s in sites if site_key(s.name_norm) == key]
    if hits:
        return _best(hits), "exact", 1.0
    base = base_site_key(name_norm)
    hits = [s for s in sites if base_site_key(s.name_norm) == base]
    if len(hits) == 1:
        return hits[0], "paren", max(_score(hits[0]), 0.9)
    canon = site_key(canonical_site_name(name_norm))
    hits = [s for s in sites if site_key(canonical_site_name(s.name_norm)) == canon]
    if len(hits) == 1:
        return hits[0], "canonical", _score(hits[0])
    hits = [s for s in sites if len(k := site_key(s.name_norm)) >= 10 and key.startswith(k)]
    if len(hits) == 1:
        return hits[0], "prefix", _score(hits[0])
    return None, "none", 0.0


def _pick_site(sites: list[Site], name_norm: str) -> Site | None:
    return match_site(sites, name_norm)[0]


async def _site_for(db: AsyncSession, company_id: uuid.UUID, name: str, name_norm: str, kind_guess: str,
                    overrides: dict | None = None) -> Site:
    """The site a sheet's lines belong to. The operator's review-ahead mapping (vr_report_files.site_overrides,
    name_norm → site_id | "new") wins; otherwise fuzzy match on past sites; else a new site is created and the
    confirmed spelling is recorded in its aliases, so the next run matches exactly."""
    if overrides is not None and name_norm in overrides:
        chosen = overrides[name_norm]
        if chosen != "new":
            site = await db.get(Site, uuid.UUID(str(chosen)))
            if site is not None and site.company_id == company_id:
                if name != site.name and name not in site.aliases:
                    site.aliases = [*site.aliases, name]
                return site
    sites = (await db.execute(select(Site).where(Site.company_id == company_id))).scalars().all()
    site = _pick_site(list(sites), name_norm)
    if site is None:
        site = Site(company_id=company_id, name=name, name_norm=name_norm, kind=SiteKind(kind_guess), kind_confirmed=False)
        db.add(site)
        await db.flush()
    return site


async def _parse_files(db: AsyncSession, report: Report, lexicon, overrides: dict[uuid.UUID, dict[str, dict]]) -> int:
    files = (await db.execute(select(ReportFile).where(ReportFile.report_id == report.id).order_by(ReportFile.created_at))).scalars().all()
    parsed_ok = 0
    for index, rfile in enumerate(files, start=1):
        await _progress(db, report, "parse", index - 1, len(files), rfile.filename)
        await activity.log_activity(db, report.id, "parse", f"در حال خواندن فایل «{rfile.filename}» ({index} از {len(files)})", kind="step")
        rfile.sheet_log, rfile.warnings, rfile.error_message = [], [], None
        try:
            document = await db.get(Document, rfile.document_id) if rfile.document_id else None
            if document is None or document.project_id != report.project_id:
                raise ValueError("Source document is no longer available")
            path = service.resolve_document_path(document)
            extraction = await asyncio.to_thread(extract_file, path, lexicon, report.period_label, overrides.get(rfile.id), rfile.kind == "monthly_plan" or rfile.forecast_for != "auto", rfile.kind == "monthly_pv", file_name=rfile.filename, with_analytics=get_settings().vr_analytics_enabled)
        except Exception as exc:
            logger.warning("Volume report %s: file %s failed: %s", report.id, rfile.filename, exc)
            rfile.status = FileStatus.FAILED
            rfile.error_message = (getattr(exc, "detail", None) or str(exc))[:500]
            await activity.log_activity(db, report.id, "parse", f"فایل «{rfile.filename}» خوانده نشد: {rfile.error_message}", kind="error", commit=False)
            continue
        rfile.sheet_log, rfile.warnings, rfile.suggested_company = extraction.sheet_log, extraction.warnings, extraction.suggested_company
        await service.store_evm_extraction(db, report, rfile, extraction)
        ok_sheets = [sh for sh in extraction.sheets if sh.status == "ok"]
        skipped = [e["sheet"] for e in extraction.sheet_log if not e.get("used")]
        await activity.log_activity(
            db, report.id, "parse",
            f"فایل «{rfile.filename}»: {len(ok_sheets)} شیت درآمد خوانده شد"
            + (f" ({sum(1 for sh in ok_sheets if sh.basis == 'planned')} شیت برنامه/پیش‌بینی)" if any(sh.basis == "planned" for sh in ok_sheets) else "")
            + f"، {len(skipped)} شیت نادیده گرفته شد",
            kind="success" if ok_sheets else "warn", detail={"skipped_sheets": skipped[:30], "warnings": len(extraction.warnings)}, commit=False)
        for sheet in extraction.sheets:
            if sheet.status != "ok":
                continue
            site = await _site_for(db, rfile.company_id, sheet.site_name, sheet.site_name_norm, sheet.site_kind_guess,
                                   rfile.site_overrides or None)
            await activity.log_activity(db, report.id, "parse", f"کارگاه «{sheet.site_name}»: {len(sheet.lines)} ردیف خوانده شد", kind="info",
                                        detail={"sheet": sheet.sheet_name, "kind_guess": sheet.site_kind_guess}, commit=False)
            for line in sheet.lines:
                db.add(Line(
                    report_file_id=rfile.id, site_id=site.id, sheet_name=line.sheet_name, row_no=line.row_no,
                    section_heading=line.section_heading, description_raw=line.description_raw,
                    description_norm=line.description_norm, tokens=line.tokens, unit_raw=line.unit_raw,
                    unit_norm=line.unit_norm, unit_dim=Dimension(line.unit_dim), quantity=line.quantity,
                    flags={**line.flags, "role_hint": line.role_hint},
                    group_key=group_key(line.description_norm, line.unit_norm, site.kind.value), basis=sheet.basis,
                ))
        rfile.status = FileStatus.PARSED
        parsed_ok += 1
        if get_settings().vr_analytics_enabled:
            # Opt-in pass: must never affect the quantities/review above — any failure is a warning on the file.
            try:
                await service.store_analytics_extraction(db, report, rfile, extraction)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Volume report %s: analytics pass failed for %s: %s", report.id, rfile.filename, exc)
                rfile.warnings.append({"code": "analytics_store_failed"})
                await activity.log_activity(db, report.id, "parse", f"خواندن هزینه/قیمت فایل «{rfile.filename}» ناموفق بود", kind="warn", commit=False)
        await db.flush()
    return parsed_ok


async def _classify(db: AsyncSession, report: Report, lexicon, preserved: dict[str, Classification]) -> None:
    pairs = await service._report_lines(db, report.id)
    first: dict[str, Line] = {}
    for line, _ in pairs:
        first.setdefault(line.group_key, line)
    decisions = {d.key_hash: d for d in (await db.execute(select(Decision).where(Decision.revoked_at.is_(None)))).scalars()}
    items = {i.id: i for i in (await db.execute(select(Item))).scalars()}
    tally: dict[str, int] = {}
    for key, line in first.items():
        values: dict
        if key in preserved:
            old = preserved[key]
            values = dict(disposition=old.disposition, item_id=old.item_id, role=old.role, exclude_reason=old.exclude_reason,
                          source=old.source, confirmed=old.confirmed, decision_id=old.decision_id,
                          decided_by=old.decided_by, decided_at=old.decided_at, reason=old.reason)
        elif (reason := lexicon.hard_exclusion_reason(line.tokens)) is not None:
            values = dict(disposition=Disposition.EXCLUDED, exclude_reason=ExcludeReason(reason), source=ClassificationSource.SYSTEM,
                          confirmed=True, reason="hard_exclusion")
        elif line.unit_dim in (Dimension.NONPHYSICAL, Dimension.TIME):
            values = dict(disposition=Disposition.NONPHYSICAL, source=ClassificationSource.SYSTEM, confirmed=True, reason="nonphysical_unit")
        elif (decision := decisions.get(key)) is not None and decision.item_id is not None and not (
            items.get(decision.item_id) and items[decision.item_id].is_active
        ):
            # The remembered item was deactivated/removed: not applied automatically, flagged for a fresh decision.
            values = dict(disposition=Disposition.NEEDS_INPUT, source=ClassificationSource.SYSTEM, confirmed=False, reason="memory_item_inactive")
        elif decision is not None:
            decision.hits += 1
            values = dict(disposition=decision.disposition, item_id=decision.item_id, role=decision.role, exclude_reason=decision.exclude_reason,
                          source=ClassificationSource.MEMORY, confirmed=True, decision_id=decision.id, reason="memory_exact")
        else:
            values = dict(disposition=Disposition.NEEDS_INPUT, source=ClassificationSource.SYSTEM, confirmed=False, reason="awaiting_classification")
        hint = (line.flags.get("role_hint") or "na").lower()
        role_default = Role(hint) if hint in Role._value2member_map_ else Role.NA
        values.setdefault("role", role_default)
        tally[values.get("reason") or "other"] = tally.get(values.get("reason") or "other", 0) + 1
        db.add(Classification(report_id=report.id, group_key=key, **values))
    await db.flush()
    parts = [f"{tally[k]} {label}" for k, label in _CLASSIFY_LABELS if tally.get(k)]
    await activity.log_activity(db, report.id, "classify", f"{len(first)} گروه یکتا از ردیف‌ها ساخته شد" + (": " + "، ".join(parts) if parts else ""),
                                kind="success", detail={"groups": len(first), "by_reason": tally}, commit=False)


async def _execute(db: AsyncSession, report: Report) -> None:
    await ensure_seeded(db)
    lexicon = await service.load_lexicon(db)
    file_ids = select(ReportFile.id).where(ReportFile.report_id == report.id)
    # Human decisions survive a re-run (group keys are stable); everything derived is rebuilt.
    preserved = {
        c.group_key: c for c in (await db.execute(select(Classification).where(
            Classification.report_id == report.id, Classification.source == ClassificationSource.HUMAN))).scalars()
    }
    snapshot = {k: Classification(**{col.name: getattr(c, col.name) for col in Classification.__table__.columns if col.name != "id"}) for k, c in preserved.items()}
    positions = select(Line.report_file_id, Line.sheet_name, Line.quantity, Line.group_key).where(Line.report_file_id.in_(file_ids))
    before = (await db.execute(positions)).all()
    await db.execute(delete(Line).where(Line.report_file_id.in_(file_ids)))  # cascades to line results
    await db.execute(delete(EvmRow).where(EvmRow.report_file_id.in_(file_ids)))
    await db.execute(delete(IncomeTotal).where(IncomeTotal.report_file_id.in_(file_ids)))
    await db.execute(delete(PvPlanRow).where(PvPlanRow.report_file_id.in_(file_ids)))
    await db.execute(delete(Classification).where(Classification.report_id == report.id))
    await db.flush()
    overrides = {
        f.id: {e["sheet"]: e["layout_override"] for e in f.sheet_log if e.get("layout_override")}
        for f in (await db.execute(select(ReportFile).where(ReportFile.report_id == report.id))).scalars()
    }
    if not await _parse_files(db, report, lexicon, overrides):
        report.status, report.error_message = ReportStatus.FAILED, "None of the files could be read"
        await activity.log_activity(db, report.id, "done", "هیچ‌کدام از فایل‌ها خوانده نشد", kind="error", commit=False)
        await db.commit()
        return
    after = (await db.execute(positions)).all()
    for old_key, new_key in carried_keys(before, after, set(snapshot)).items():
        snapshot.setdefault(new_key, snapshot[old_key])
    await _progress(db, report, "classify", 0, 1)
    await _classify(db, report, lexicon, snapshot)
    await _agent_and_finish(db, report, lexicon)


async def _agent_and_finish(db: AsyncSession, report: Report, lexicon) -> None:
    """Agent pass for the groups nobody decided yet, then deterministic resolve and the status."""
    open_qs = (await db.execute(
        select(Question).where(Question.report_id == report.id, Question.status == QuestionStatus.OPEN)
    )).scalars().all()
    asked_keys = {k for q in open_qs for k in q.group_keys}
    if asked_keys:
        await db.execute(
            update(Classification).where(
                Classification.report_id == report.id, Classification.disposition == Disposition.NEEDS_INPUT,
                Classification.reason == "awaiting_classification", Classification.group_key.in_(asked_keys),
            ).values(reason="asked")
        )
    pending = int(await db.scalar(
        select(func.count()).select_from(Classification).where(
            Classification.report_id == report.id, Classification.disposition == Disposition.NEEDS_INPUT, Classification.reason == "awaiting_classification")
    ) or 0)
    open_layout_sheets = {(q.spec.get("file_id"), q.spec.get("sheet")) for q in open_qs if q.spec.get("system") == "layout"}
    unknown_layouts = any(
        e.get("layout_unknown") and (str(f.id), e.get("sheet")) not in open_layout_sheets
        for f in (await db.execute(select(ReportFile).where(ReportFile.report_id == report.id))).scalars()
        for e in f.sheet_log
    )
    if pending or unknown_layouts:
        await _progress(db, report, "agent", 0, 1, f"{pending} groups")
        await activity.log_activity(db, report.id, "agent", f"شروع بررسی هوشمند: {pending} گروه نیازمند تصمیم" if pending else "شروع بررسی هوشمند چیدمان شیت‌ها",
                                    kind="step", detail={"pending": pending})
        provider = None
        try:
            provider = get_vr_llm_provider()
        except Exception:  # missing configuration: leave the groups for humans
            logger.warning("Volume report %s: no LLM provider available", report.id)
        if provider is not None:
            run = await agent_runner.run_pass(db, report, provider, lexicon, get_settings().llm_vr_model or get_settings().llm_model)
            await activity.log_activity(
                db, report.id, "agent", f"بررسی هوشمند تمام شد ({run.steps} گام)", kind="error" if run.status.value == "failed" else "success",
                detail={"steps": run.steps, "model": run.model, "prompt_tokens": run.prompt_tokens, "completion_tokens": run.completion_tokens})
        else:
            await activity.log_activity(db, report.id, "agent", "مدل زبانی تنظیم نشده است؛ گروه‌ها برای تصمیم شما می‌مانند", kind="warn", commit=False)
            await db.execute(update(Classification).where(Classification.report_id == report.id, Classification.reason == "awaiting_classification").values(reason="agent_failed"))
            await db.commit()
    await _progress(db, report, "compute", 0, 1)
    await activity.log_activity(db, report.id, "compute", "محاسبه‌ی نتایج (تبدیل واحد و جمع‌بندی)", kind="step")
    await service.recompute(db, report)
    await questions._supersede_resolved(db, report, recomputed=True)
    await questions.refresh_system_questions(db, report)
    await questions.trim_open_questions(db, report)
    causes = await service.gate_causes(db, report)
    report.status = service.derive_status(causes)
    report.progress = {"step": "done", "done": 1, "total": 1, "message": ""}
    open_q = await db.scalar(select(func.count()).select_from(Question).where(Question.report_id == report.id, Question.status == QuestionStatus.OPEN))
    outcome = {ReportStatus.AWAITING_USER: "در انتظار پاسخ شما", ReportStatus.NEEDS_REVIEW: "آماده‌ی بازبینی", ReportStatus.READY: "آماده‌ی انتشار"}.get(report.status, report.status.value)
    await activity.log_activity(db, report.id, "done", f"پردازش پایان یافت: {outcome}" + (f" — {open_q} سؤال باز" if open_q else ""), kind="success",
                                detail={"status": report.status.value, "open_questions": open_q or 0}, commit=False)
    await db.commit()
    if report.status == ReportStatus.READY:
        service._enqueue_weekly_pack(report.id, "auto")


async def _continue(db: AsyncSession, report: Report) -> None:
    """Next pass after answers: parses any newly added pending files, otherwise retries groups the agent has not decided."""
    has_pending_files = await db.scalar(
        select(func.count()).select_from(ReportFile).where(ReportFile.report_id == report.id, ReportFile.status == FileStatus.PENDING)
    )
    if has_pending_files:
        await _execute(db, report)
        return
    await ensure_seeded(db)
    lexicon = await service.load_lexicon(db)
    await db.execute(update(Classification).where(
        Classification.report_id == report.id, Classification.disposition == Disposition.NEEDS_INPUT,
        Classification.reason.in_(["agent_failed", "agent_incomplete", "asked"]), Classification.source != ClassificationSource.HUMAN,
    ).values(reason="awaiting_classification"))
    await db.commit()
    await _agent_and_finish(db, report, lexicon)


def _lock_key(report_id: uuid.UUID) -> int:
    return int.from_bytes(report_id.bytes[:8], "big", signed=True)


async def run_report(report_id: uuid.UUID, mode: str = "full", user_id: uuid.UUID | None = None) -> None:
    """One job per report at a time: a session-level advisory lock on its own connection (a duplicate job is skipped).
    The agent's model calls are charged to `user_id` (whoever started the run), see features/usage."""
    with usage_scope(user_id, "vr_agent"):
        await _run_report_locked_by_advisory(report_id, mode)


async def _run_report_locked_by_advisory(report_id: uuid.UUID, mode: str) -> None:
    async with engine.connect() as lock_conn:
        if not await lock_conn.scalar(select(func.pg_try_advisory_lock(_lock_key(report_id)))):
            logger.info("Volume report %s skipped: another job holds the lock", report_id)
            return
        try:
            await _run_locked(report_id, mode)
        finally:
            await lock_conn.scalar(select(func.pg_advisory_unlock(_lock_key(report_id))))


async def _run_locked(report_id: uuid.UUID, mode: str) -> None:
    async with async_session_factory() as db:
        report = await db.get(Report, report_id)
        if report is None or report.status != ReportStatus.PROCESSING:
            logger.info("Volume report %s skipped: not in processing state", report_id)
            return
        try:
            await activity.log_activity(db, report_id, "start", "ادامه‌ی پردازش پس از پاسخ‌های شما" if mode == "continue" else "پردازش گزارش شروع شد",
                                        kind="info", detail={"mode": mode}, new_attempt=True)
            await (_continue(db, report) if mode == "continue" else _execute(db, report))
        except Exception as exc:
            logger.exception("Volume report %s failed", report_id)
            await db.rollback()
            await db.execute(update(Report).where(Report.id == report_id).values(
                status=ReportStatus.FAILED, error_message=f"Processing failed: {type(exc).__name__}"))
            await activity.log_activity(db, report_id, "done", "پردازش با خطا متوقف شد", kind="error", detail={"error": type(exc).__name__})


def run_report_sync(report_id: uuid.UUID, mode: str = "full", user_id: uuid.UUID | None = None) -> None:
    """RQ entry point."""
    asyncio.run(run_report(report_id, mode, user_id))
