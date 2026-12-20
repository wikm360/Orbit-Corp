"""Coordination of the daily-payments flow: upload → preview → manual fixes → run → export.

Service commits; the router stays thin. Access is `can_use_daily_payments` (checked again here, not only in the
router dependency) and a batch is visible to its creator and to admins only. Rahkaran reads are bulk
(one query per batch) and LLM assists run concurrently with thinking disabled; their token usage is recorded
against the batch creator (purpose `dp`) and jobs are refused with 429 once the creator is past their quota.
Preview and run run as
BACKGROUND JOBS: state lives on `dp_batches` (progress/stage/cancel) and every step writes a `dp_job_events`
line, so the UI can poll, cancel, and survive a page refresh. Names/shebas live in the DB and events only —
never in logs. Sheba/person names never reach the logs and the LLM only ever proposes names or extracts a
sheba string.
"""

import asyncio
import hashlib
import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.text_normalization import norm_key
from app.core.database import async_session_factory
from app.features.usage.service import enforce_quota, usage_scope

from . import parser, project_match, rahkaran, schemas, seed_data
from .decision import DecisionInput, decide
from .models import BatchStatus, DpBatch, DpJobEvent, DpPersonAlias, DpProjectCode, DpRow, DpVoucherLine
from .models import JobState

logger = logging.getLogger(__name__)

# Voucher-mention dominance for ambiguous pools: a candidate with 10x (and ≥5) more name-mentioning
# vouchers than the runner-up is THE payee (4026 vs 2 = the dual-name tanhoh case); close counts (3 vs 2,
# the two real «حسن شجاعی» accounts) stay with the user.
EVIDENCE_DOMINANCE_FACTOR = 10
EVIDENCE_MIN_TOP_HITS = 5

WARNING_DUPLICATE = "duplicate_upload"
WARNING_TOTAL_MISMATCH = "total_mismatch"
FLAG_FUZZY = "fuzzy_match"
FLAG_LLM = "llm_match"

# In-process task registry (references kept so GC cannot swallow the tasks — known-issues pattern).
_jobs: dict[uuid.UUID, asyncio.Task] = {}


def _check_access(context: UserContext) -> None:
    # Second gate besides the router dependency: revocation must apply mid-request too.
    if not context.can_use_daily_payments:
        raise ForbiddenError("Daily-payments access is required for this action")


async def _get_owned_batch(
    db: AsyncSession, batch_id: uuid.UUID, context: UserContext, *, with_rows: bool = False
) -> DpBatch:
    _check_access(context)
    query = select(DpBatch)
    if with_rows:
        query = query.options(selectinload(DpBatch.rows))
    batch = (await db.execute(query.where(DpBatch.id == batch_id))).scalar_one_or_none()
    if batch is None:
        raise NotFoundError("Batch not found")
    # Creator and admins only; another accounting user gets a 404 (no existence leak — confirmed spec).
    if batch.created_by != context.id and not context.is_admin:
        raise NotFoundError("Batch not found")
    return batch


def _clean_sheba(text: str | None) -> str | None:
    if not text:
        return None
    return rahkaran.normalize_sheba(text)


def _project_row_state(
    row: DpRow, project_codes: dict[str, str], outcomes: dict[str, project_match.ProjectMatch]
) -> tuple[list[str], list[dict]]:
    """Per-row project flags + stored candidates. Mapped exactly → nothing; resolved by the ladder → informational
    flag (`project_fuzzy` only when not just a normalization difference); otherwise `project_no_code`
    (+ `project_ambiguous` / `project_suggested` with the candidate list)."""
    outcome = outcomes.get(row.project_name_norm)
    if outcome is None:
        return ([] if row.project_name_norm in project_codes else ["project_no_code"]), []
    if outcome.resolved:
        if outcome.status == "found":
            return ["project_found"], []
        return (["project_fuzzy"] if outcome.score < 1.0 else []), []
    flags = ["project_no_code"]
    if outcome.status == "ambiguous":
        flags.append("project_ambiguous")
    elif outcome.status == "suggested":
        flags.append("project_suggested")
    return flags, [c.as_dict() for c in outcome.candidates]


def _row_read(row: DpRow, project_codes: dict[str, str]) -> schemas.RowRead:
    data = schemas.RowRead.model_validate(row)
    data.project_code = project_codes.get(row.project_name_norm)
    return data


async def _project_code_map(db: AsyncSession) -> dict[str, str]:
    rows = (await db.execute(select(DpProjectCode).where(DpProjectCode.enabled.is_(True)))).scalars().all()
    return {r.project_name_norm: r.code for r in rows}


async def _alias_map(db: AsyncSession) -> dict[str, rahkaran.DlCandidate]:
    rows = (await db.execute(select(DpPersonAlias))).scalars().all()
    return {
        r.alias_norm: rahkaran.DlCandidate(
            dl_code=r.level4_code,
            dl_title=r.person_name,
            title_norm=r.alias_norm,  # alias equality key
            head_norm=r.alias_norm,
            tokens=frozenset(norm_key(r.person_name).split()),
        )
        for r in rows
    }


# ------------------------------------------------------------------- upload / listing / detail

async def create_batch(db: AsyncSession, data: bytes, filename: str, context: UserContext) -> schemas.BatchDetail:
    _check_access(context)
    settings = get_settings()
    parsed = await asyncio.to_thread(parser.parse_workbook, data, settings.dp_max_rows)

    warnings: list[dict] = []
    content_hash = hashlib.sha256(data).hexdigest()
    duplicate = (
        await db.execute(select(DpBatch.id).where(DpBatch.content_hash == content_hash).limit(1))
    ).scalar_one_or_none()
    if duplicate:
        warnings.append({"code": WARNING_DUPLICATE, "batch_id": str(duplicate)})
    if parser.total_mismatch(parsed):
        warnings.append({
            "code": WARNING_TOTAL_MISMATCH,
            "input_total": str(parsed.input_total),
            "file_total": str(parsed.file_total),
        })

    batch = DpBatch(
        id=uuid.uuid4(),  # explicit: rows reference it before the first flush
        filename=filename or "upload.xlsx",
        content_hash=content_hash,
        input_total=parsed.input_total,
        file_total=parsed.file_total,
        warnings=warnings,
        created_by=context.id,
    )
    db.add(batch)
    await db.flush()  # dp_batches must exist before its rows reference it (rows carry a scalar batch_id)
    db.add_all(
        DpRow(
            batch_id=batch.id,
            row_no=r.row_no,
            sheet_name=r.sheet_name,
            raw_name=r.raw_name,
            name_norm=r.name_norm,
            project_name=r.project_name,
            project_name_norm=r.project_name_norm,
            voucher_date=r.voucher_date,
            amount=r.amount,
            deposited=r.deposited,
        )
        for r in parsed.rows
    )
    await seed_project_codes(db)
    await db.commit()
    return await get_batch(db, batch.id, context)


async def seed_project_codes(db: AsyncSession) -> None:
    """Idempotent lazy seed of dp_project_codes from codes.txt (runs inside the caller's transaction)."""
    count = (await db.execute(select(func.count()).select_from(DpProjectCode))).scalar_one()
    if count:
        return
    db.add_all(
        DpProjectCode(project_name_norm=name_norm, code=code, source="seed")
        for name_norm, code in seed_data.SEED_PROJECT_CODES_NORM.items()
    )


async def list_batches(db: AsyncSession, context: UserContext, limit: int = 50, offset: int = 0) -> schemas.BatchPage:
    _check_access(context)
    base = select(DpBatch)
    if not context.is_admin:
        base = base.where(DpBatch.created_by == context.id)
    query = base.options(selectinload(DpBatch.rows), selectinload(DpBatch.lines))
    query = query.order_by(DpBatch.created_at.desc(), DpBatch.id).limit(limit).offset(offset)
    batches = (await db.execute(query)).scalars().unique().all()
    count_query = select(func.count()).select_from(DpBatch)
    if not context.is_admin:
        count_query = count_query.where(DpBatch.created_by == context.id)
    total = (await db.execute(count_query)).scalar_one()
    items = []
    for batch in batches:
        item = schemas.BatchRead.model_validate(batch)
        item.row_count = len(batch.rows)
        item.line_count = len(batch.lines)
        items.append(item)
    return schemas.BatchPage(items=items, total=total)


async def get_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.BatchDetail:
    batch = await _get_owned_batch(db, batch_id, context)
    rows = (
        await db.execute(select(DpRow).where(DpRow.batch_id == batch.id).order_by(DpRow.row_no))
    ).scalars().all()
    lines = (
        await db.execute(select(DpVoucherLine).where(DpVoucherLine.batch_id == batch.id).order_by(DpVoucherLine.line_no))
    ).scalars().all()
    project_codes = await _project_code_map(db)

    # Build from BatchRead first: validating the ORM batch directly would lazy-load batch.rows/lines.
    detail = schemas.BatchDetail(**schemas.BatchRead.model_validate(batch).model_dump())
    detail.row_count = len(rows)
    detail.line_count = len(lines)
    detail.rows = [_row_read(row, project_codes) for row in rows]
    detail.lines = [schemas.LineRead.model_validate(line) for line in lines]
    return detail


# ------------------------------------------------------------------- background jobs

@dataclass
class _JobUser:
    id: uuid.UUID
    is_admin: bool


class _JobCancelled(Exception):
    """Raised cooperatively between job steps when the user hit cancel."""


def _job_running(batch_id: uuid.UUID) -> bool:
    task = _jobs.get(batch_id)
    return task is not None and not task.done()


async def job_state(
    db: AsyncSession, batch_id: uuid.UUID, context: UserContext, after_seq: int = 0
) -> schemas.JobState:
    batch = await _get_owned_batch(db, batch_id, context)
    events = (
        await db.execute(
            select(DpJobEvent)
            .where(DpJobEvent.batch_id == batch_id, DpJobEvent.seq > after_seq)
            .order_by(DpJobEvent.seq)
            .limit(500)
        )
    ).scalars().all()
    return schemas.JobState(
        batch_id=batch.id,
        job_type=batch.job_type,
        job_state=batch.job_state,
        progress=batch.job_progress,
        stage=batch.job_stage,
        cancel_requested=batch.cancel_requested,
        status=batch.status.value,
        last_run=batch.last_run,
        events=[schemas.JobEvent.model_validate(e) for e in events],
    )


async def _start_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext, kind: str) -> schemas.JobState:
    _check_access(context)
    await enforce_quota(context.user)  # 429 once the creator is past their token/dollar quota (like chat)
    if _job_running(batch_id):
        raise ConflictError("A job is already running for this batch")
    batch = await _get_owned_batch(db, batch_id, context)
    has_rows = (
        await db.execute(select(DpRow.id).where(DpRow.batch_id == batch_id).limit(1))
    ).scalar_one_or_none()
    if not has_rows:
        raise BadRequestError("Batch has no rows")
    await db.execute(delete(DpJobEvent).where(DpJobEvent.batch_id == batch_id))
    batch.job_type = kind
    batch.job_state = JobState.RUNNING.value
    batch.job_progress = 0
    batch.job_stage = "در صف اجرا"
    batch.cancel_requested = False
    if kind == "run":
        batch.status = BatchStatus.PROCESSING
    await db.commit()

    task = asyncio.create_task(_job_task(batch_id, kind, _JobUser(context.id, context.is_admin)))
    _jobs[batch_id] = task
    task.add_done_callback(lambda _t: _jobs.pop(batch_id, None))
    return await job_state(db, batch_id, context)


async def start_preview_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    return await _start_job(db, batch_id, context, "preview")


async def start_run_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    return await _start_job(db, batch_id, context, "run")


async def cancel_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        batch.cancel_requested = True
        await db.commit()
    return await job_state(db, batch_id, context)


async def _job_task(batch_id: uuid.UUID, kind: str, user: _JobUser) -> None:
    """The background worker: its own session (the request's session closes when the response returns)."""
    try:
        async with async_session_factory() as session:
            runner = _JobRunner(session, batch_id, user, kind)
            await runner.run()
    except Exception as exc:  # noqa: BLE001 - the failure is recorded on the batch, never surfaced raw
        # Type + python message only (never row names/sheba) so ops can diagnose from the server log.
        logger.warning("daily-payments %s job failed: %s: %s", kind, type(exc).__name__, exc)


class _JobRunner:
    """Runs one preview/run job: writes progress + events as it goes and honours cooperative cancellation."""

    def __init__(self, session: AsyncSession, batch_id: uuid.UUID, user: _JobUser, kind: str) -> None:
        self.session = session
        self.batch_id = batch_id
        self.user = user
        self.kind = kind
        self.seq = 0

    async def _load_batch(self) -> DpBatch:
        result = await self.session.execute(select(DpBatch).where(DpBatch.id == self.batch_id))
        batch = result.scalar_one_or_none()
        if batch is None:
            raise NotFoundError("Batch not found")
        if batch.created_by != self.user.id and not self.user.is_admin:
            raise ForbiddenError()
        return batch

    async def _emit(self, level: str, message: str, detail: dict | None = None) -> None:
        self.seq += 1
        self.session.add(DpJobEvent(batch_id=self.batch_id, seq=self.seq, level=level, message=message, detail=detail or {}))

    async def _commit(self) -> None:
        # Committing per step is what makes progress/events visible to the polling request.
        await self.session.commit()

    async def _progress(self, batch: DpBatch, pct: int, stage: str) -> None:
        batch.job_progress = max(batch.job_progress, pct)
        batch.job_stage = stage
        await self._commit()

    async def _check_cancel(self, batch: DpBatch) -> None:
        await self.session.refresh(batch, attribute_names=["cancel_requested"])
        if batch.cancel_requested:
            raise _JobCancelled()

    async def _finish(self, batch: DpBatch, stage: str) -> None:
        batch.job_state = JobState.DONE.value
        batch.job_progress = 100
        batch.job_stage = stage
        batch.cancel_requested = False
        await self._commit()

    async def _fail(self, message: str) -> None:
        try:
            batch = await self._load_batch()
            batch.job_state = JobState.FAILED.value
            batch.job_stage = f"خطا: {message}"
            if self.kind == "run":
                batch.status = BatchStatus.FAILED
            await self._commit()
        except Exception:  # noqa: BLE001 - best-effort bookkeeping on top of an already-failing job
            await self.session.rollback()

    async def _cancel(self) -> None:
        try:
            batch = await self._load_batch()
            batch.job_state = JobState.CANCELLED.value
            batch.job_stage = "لغو شد توسط کاربر"
            if self.kind == "run":
                batch.status = BatchStatus.CANCELLED
            await self._emit("warn", "اجرای کار توسط کاربر لغو شد")
            await self._commit()
        except Exception:  # noqa: BLE001
            await self.session.rollback()

    async def run(self) -> None:
        batch = await self._load_batch()
        try:
            with usage_scope(self.user.id, "dp"):  # model assists metered to the batch creator
                if self.kind == "preview":
                    await self._preview(batch, 0, 100)
                else:
                    # One-button run: the matching pass is part of the run (manual/LLM-confirmed rows survive it).
                    await self._preview(batch, 0, 55)
                    await self._run_voucher(batch, 55, 100)
            await self._check_cancel(batch)
            await self._finish(batch, "تمام شد")
        except _JobCancelled:
            await self._cancel()
        except BadRequestError as exc:
            await self.session.rollback()
            await self._fail(exc.detail if isinstance(exc.detail, str) else "خطای ورودی")
            await self._emit("error", f"خطا: {exc.detail}")
            await self._commit()
        except Exception as exc:  # noqa: BLE001 - record, never surface raw driver details
            await self.session.rollback()
            await self._fail(type(exc).__name__)
            await self._emit("error", f"خطای غیرمنتظره: {type(exc).__name__}")
            await self._commit()

    # ---------------------------------------------------------------- preview

    async def _resolve_projects(
        self, rows: list[DpRow], project_codes: dict[str, str], reader: "rahkaran.RahkaranReader"
    ) -> dict[str, project_match.ProjectMatch]:
        """Project ladder for every distinct unmapped name: fuzzy vs the registered names → Rahkaran 66xxxx
        search (+ activity tie-break for identical titles). Resolved names are registered in `dp_project_codes`
        (`source=auto`) AND added to `project_codes` in place, so later uploads and the run phase hit them
        directly. Ambiguous/suggested/unfound names register nothing (candidates are logged and stored on rows)."""
        names: dict[str, str] = {}
        for row in rows:
            if row.project_name_norm and row.project_name_norm not in project_codes:
                names.setdefault(row.project_name_norm, row.project_name)
        outcomes: dict[str, project_match.ProjectMatch] = {}
        if not names:
            return outcomes
        registered_names = dict(project_codes)  # snapshot: names resolved during this pass don't feed later fuzzy matches
        centers: list[rahkaran.DlCandidate] | None = None
        for name_norm, raw in names.items():
            match = project_match.fuzzy_mapping_match(raw, registered_names)
            stage = "نگاشت ثبت‌شده"
            if match.status == "none":
                stage = "راهکاران"
                if centers is None:
                    centers = await reader.project_centers()
                    await self._emit("info", f"جستجوی پروژه: {len(centers)} قرارداد/مرکز هزینه 66xxxx فعال")
                match = project_match.search_centers(raw, centers)
                if match.needs_activity:
                    activity = await reader.project_recent_activity([c.code for c in match.candidates])
                    match = project_match.apply_activity(match, activity)
            outcomes[name_norm] = match
            listing = ", ".join(f"{c.code}«{c.title[:40]}»" for c in match.candidates[:3])
            if match.resolved:
                project_codes[name_norm] = match.code or ""
                await self._emit(
                    "info",
                    f"پروژه «{raw}» در نگاشت نبود — {stage}: {match.code} «{match.title}» ({match.reason}؛ به نگاشت افزوده شد)",
                    {"project": name_norm, "code": match.code, "stage": stage},
                )
            elif match.status == "ambiguous":
                await self._emit(
                    "warn",
                    f"پروژه «{raw}»: چند نامزد ({stage}) — سطح ۵ خالی می‌ماند؛ نامزدها: {listing}. نگاشت درست را در «کد پروژه‌ها» ثبت کنید",
                    {"project": name_norm, "stage": stage},
                )
            elif match.status == "suggested":
                await self._emit(
                    "warn",
                    f"پروژه «{raw}»: فقط یک پیشنهاد ضعیف {listing} — اعمال نشد؛ در صورت درستی در «کد پروژه‌ها» ثبت کنید",
                    {"project": name_norm, "stage": stage},
                )
            else:
                await self._emit("warn", f"پروژه «{raw}» در نگاشت و راهکاران پیدا نشد — سطح ۵ خالی می‌ماند", {"project": name_norm})
        resolved = {n: m for n, m in outcomes.items() if m.resolved}
        if resolved:
            # A disabled mapping row for the same name must not be duplicated (unique key) — the admin turned it off.
            existing = {r for (r,) in (await self.session.execute(select(DpProjectCode.project_name_norm))).all()}
            added = 0
            for name_norm, match in resolved.items():
                if name_norm in existing:
                    continue
                self.session.add(
                    DpProjectCode(project_name_norm=name_norm, code=match.code or "", source="auto", matched_title=(match.title or "")[:500])
                )
                added += 1
            await self._emit("info", f"{added} نگاشت پروژهٔ جدید (auto) ذخیره شد تا آپلودهای بعدی مستقیم استفاده کنند")
        return outcomes

    async def _preview(self, batch: DpBatch, lo: int = 0, hi: int = 100) -> None:
        """Matching pass. `lo..hi` is the progress window this phase occupies (run embeds it at 0..55).
        Model assists inside are metered to the batch creator (purpose `dp`)."""
        def _pct(fraction: float) -> int:
            return lo + int((hi - lo) * fraction)

        settings = get_settings()
        rows = (
            await self.session.execute(select(DpRow).where(DpRow.batch_id == batch.id).order_by(DpRow.row_no))
        ).scalars().all()
        if not rows:
            raise BadRequestError("Batch has no rows")
        await self._emit("info", f"تطبیق {len(rows)} ردیف: نام مستعار → دقیق/عنوان کامل → فازی → شواهد سند → رفع ابهام پروژه")
        await self._progress(batch, _pct(0.05), "بارگذاری حافظه تطبیق و کدهای پروژه")

        aliases = await _alias_map(self.session)
        project_codes = await _project_code_map(self.session)
        await self._emit("info", f"حافظه تطبیق: {len(aliases)} نام مستعار · کد پروژه: {len(project_codes)} نگاشت")

        await self._progress(batch, _pct(0.08), "تطبیق نام پروژه‌ها")
        reader = rahkaran.RahkaranReader()
        project_outcomes = await self._resolve_projects(rows, project_codes, reader)

        await self._progress(batch, _pct(0.10), "دریافت اشخاص و شرکت‌ها از راهکاران")
        candidates = await reader.candidates()
        await self._emit("info", f"{len(candidates)} شخص/شرکت فعال از ai.dl_accounts خوانده شد")

        llm_requests: list[tuple[DpRow, tuple[str, str, list[rahkaran.DlCandidate]]]] = []
        total = len(rows)
        for index, row in enumerate(rows):
            await self._check_cancel(batch)
            outcome = rahkaran.match_person(row.raw_name, row.name_norm, candidates, aliases)
            if row.match_source in ("manual", "llm"):
                # Manual fixes and accepted LLM suggestions survive a re-preview.
                await self._emit("info", f"ردیف {row.row_no} «{row.raw_name}»: دست‌نخورده ({row.match_source}، کد {row.level4_code})")
                continue
            row.suggested_level4_code = None
            row.suggested_name = None
            flags: list[str] = []
            if outcome.level4_code:
                row.level4_code = outcome.level4_code
                row.matched_name = outcome.matched_name
                row.match_source = outcome.source
                row.confirmed = outcome.source in ("alias", "exact")
                if outcome.fuzzy:
                    flags.append(FLAG_FUZZY)
                await self._emit(
                    "info",
                    f"ردیف {row.row_no} «{row.raw_name}»: تطبیق {outcome.source} ({outcome.reason}) → {outcome.level4_code} «{outcome.matched_name}»",
                    {"row_no": row.row_no, "code": outcome.level4_code, "source": outcome.source, "reason": outcome.reason},
                )
            else:
                row.level4_code = None
                row.matched_name = None
                row.match_source = "unmatched"
                row.confirmed = False
                flags.append("person_unmatched")
                shortlist = rahkaran.fuzzy_candidates(row.name_norm, candidates)
                top = shortlist[0] if shortlist else None
                await self._emit(
                    "warn",
                    f"ردیف {row.row_no} «{row.raw_name}»: تطبیق خودکار نداشت"
                    + (f" — نزدیک‌ترین نامزد: {top.dl_code} «{top.dl_title}»" if top else ""),
                    {"row_no": row.row_no},
                )
                # Candidate pool for disambiguation: ladder ambiguity (e.g. two real «حسن شجاعی» accounts)
                # or evidence hits that pass the hard signals.
                pool: list[tuple[rahkaran.DlCandidate, int]] = [
                    (c, 0) for c, _reason in getattr(outcome, "ambiguous", []) or []
                ]
                # Evidence rung: the counterparty(ies) whose vouchers literally mention this name.
                await self._progress(batch, _pct(0.10 + 0.55 * (index + 1) / total), f"جستجوی شواهد سند برای «{row.raw_name}»")
                evidence = await rahkaran.evidence_search(row.raw_name)
                evidence_passing = [(c, hits) for c, hits in evidence if rahkaran.fuzzy_reason(row.name_norm, c)]
                if len(evidence_passing) == 1:
                    candidate, hits = evidence_passing[0]
                    row.level4_code = candidate.dl_code
                    row.matched_name = candidate.dl_title
                    row.match_source = "evidence"
                    row.confirmed = False
                    flags = [f for f in flags if f != "person_unmatched"] or []
                    flags.append("evidence_match")
                    await self._emit(
                        "info",
                        f"ردیف {row.row_no} «{row.raw_name}»: تطبیق با شواهد سند ({hits} سند حاوی نام) → {candidate.dl_code} «{candidate.dl_title}» — تأیید شما لازم است",
                        {"row_no": row.row_no, "code": candidate.dl_code, "hits": hits},
                    )
                elif evidence_passing:
                    pool = evidence_passing
                if not row.level4_code and pool:
                    # Voucher-mention disambiguation (first tiebreaker): how many vouchers of each candidate
                    # literally mention this name? A unique candidate with mentions wins — the joint dual-name
                    # tanhoh case: «غفاری-سعید» matches two accounts by string signals, but only the true
                    # «تنخواه-حسین غفاری-محمد سعید» has thousands of mentioning vouchers.
                    ev_map = {c.dl_code: h for c, h in evidence}
                    counted = [(c, ev_map.get(c.dl_code, h if h else 0)) for c, h in pool]
                    mention_positive = sorted([(c, h) for c, h in counted if h > 0], key=lambda item: -item[1])
                    dominant = (
                        len(mention_positive) > 1
                        and mention_positive[0][1] >= max(EVIDENCE_MIN_TOP_HITS, EVIDENCE_DOMINANCE_FACTOR * mention_positive[1][1])
                    )
                    if len(mention_positive) == 1 or dominant:
                        candidate, hits = mention_positive[0]
                        row.level4_code = candidate.dl_code
                        row.matched_name = candidate.dl_title
                        row.match_source = "evidence"
                        row.confirmed = False
                        flags = [f for f in flags if f != "person_unmatched"] or []
                        flags.append("evidence_match")
                        dominance_note = (
                            f" (تسلط اسناد: {hits} در برابر {mention_positive[1][1]})"
                            if dominant and len(mention_positive) > 1
                            else ""
                        )
                        await self._emit(
                            "info",
                            f"ردیف {row.row_no} «{row.raw_name}»: بین {len(pool)} نامزد، «{candidate.dl_title}» ({candidate.dl_code}) با {hits} سندِ حاوی این نام انتخاب شد{dominance_note}؛ تأیید شما لازم است",
                            {"row_no": row.row_no, "code": candidate.dl_code, "hits": hits},
                        )
                    elif len(mention_positive) > 1:
                        pool = mention_positive  # narrowed for the project-activity tiebreaker below
                if not row.level4_code and pool:
                    # Project-activity disambiguation: which candidate actually has vouchers on THIS row's
                    # project? Unique active candidate → auto (flagged); otherwise the counts go to the log.
                    contract_code = project_codes.get(row.project_name_norm)
                    if contract_code:
                        names = ", ".join(f"«{c.dl_title[:30]}»" for c, _h in pool[:4])
                        await self._emit("info", f"ردیف {row.row_no} «{row.raw_name}»: رفع ابهام بین {len(pool)} نامزد ({names}) با فعالیت در پروژه {contract_code}")
                        activity = await reader.project_activity([c.dl_code for c, _h in pool], contract_code)
                        active = [(c, activity.get(c.dl_code, {}).get("hits", 0)) for c, _h in pool]
                        active_only = [(c, hits) for c, hits in active if hits > 0]
                        if len(active_only) == 1:
                            candidate, hits = active_only[0]
                            row.level4_code = candidate.dl_code
                            row.matched_name = candidate.dl_title
                            row.match_source = "project"
                            row.confirmed = False
                            flags = [f for f in flags if f != "person_unmatched"] or []
                            flags.append("evidence_match")
                            info = activity.get(candidate.dl_code, {})
                            await self._emit(
                                "info",
                                f"ردیف {row.row_no} «{row.raw_name}»: فقط «{candidate.dl_title}» در پروژه {contract_code} سند دارد ({hits} ردیف، {info.get('first_seen')} تا {info.get('last_seen')}) → انتخاب شد؛ تأیید شما لازم است",
                                {"row_no": row.row_no, "code": candidate.dl_code, "hits": hits},
                            )
                        else:
                            detail = ", ".join(f"{c.dl_code}«{c.dl_title[:30]}»×{hits}" for c, hits in active) or "هیچ‌کدام در این پروژه سند ندارند"
                            await self._emit(
                                "warn",
                                f"ردیف {row.row_no} «{row.raw_name}»: فعالیت پروژه ابهام را برطرف نکرد ({detail}) — تصمیم با شما",
                                {"row_no": row.row_no},
                            )
                if not row.level4_code and not pool:
                    # Ambiguous/no evidence: rank the shortlist with evidence candidates first (hit count), then similarity.
                    reasons = "چند نامزد هم‌شواهد" if len(evidence_passing) > 1 else "شاهدی در شرح اسناد نبود"
                    await self._emit(
                        "warn",
                        f"ردیف {row.row_no} «{row.raw_name}»: شواهد سند قطعی نداشت ({reasons})",
                        {"row_no": row.row_no},
                    )
                    evidence_codes = {c.dl_code for c, _h in evidence_passing}
                    ranked = sorted(
                        evidence_passing,
                        key=lambda item: -item[1],
                    )
                    combined = [c for c, _h in ranked] + [c for c in shortlist if c.dl_code not in evidence_codes]
                    if settings.dp_llm_assist_enabled:
                        llm_requests.append((row, (row.raw_name, row.name_norm, combined[:10])))
            row.flags = flags
            await self._progress(batch, _pct(0.10 + 0.55 * (index + 1) / total), f"تطبیق ردیف‌ها ({index + 1}/{total})")
        # Project flags/candidates are recomputed for EVERY row (manual/LLM-kept person rows included).
        for row in rows:
            project_flags, project_candidates = _project_row_state(row, project_codes, project_outcomes)
            row.flags = [f for f in (row.flags or []) if not str(f).startswith("project_")] + project_flags
            row.project_candidates = project_candidates
        await self._commit()

        if llm_requests:
            await self._progress(batch, _pct(0.70), f"پیشنهاد هوش برای {len(llm_requests)} ردیف (موازی)")
            await self._emit("info", f"پرسش از مدل برای {len(llm_requests)} ردیف بی‌نتیجه (هم‌زمانی {settings.dp_llm_concurrency})")
            answers = await rahkaran.llm_suggest_many([req for _row, req in llm_requests])
            for (row, _req), suggestion in zip(llm_requests, answers):
                if suggestion:
                    row.suggested_level4_code, row.suggested_name = suggestion
                    row.flags = sorted(set(row.flags or []) | {FLAG_LLM})
                    await self._emit("info", f"پیشنهاد هوش برای ردیف {row.row_no}: {suggestion[0]} «{suggestion[1]}» (نیازمند تأیید شما)", {"row_no": row.row_no, "code": suggestion[0]})
                else:
                    await self._emit("warn", f"پیشنهاد هوش برای ردیف {row.row_no}: بدون پاسخ قابل‌اعتماد", {"row_no": row.row_no})
            await self._commit()
        await self._progress(batch, _pct(0.95), "ثبت نتایج تطبیق")

    # ---------------------------------------------------------------- run

    async def _run_voucher(self, batch: DpBatch, lo: int = 55, hi: int = 100) -> None:
        def _pct(fraction: float) -> int:
            return lo + int((hi - lo) * fraction)

        settings = get_settings()
        credit_codes = list(settings.dp_moein_credit_codes)
        default_moein = settings.dp_default_unmatched_moein
        target_codes = credit_codes + [default_moein]
        rows = (
            await self.session.execute(select(DpRow).where(DpRow.batch_id == batch.id).order_by(DpRow.row_no))
        ).scalars().all()
        if not rows:
            raise BadRequestError("Batch has no rows")
        await self._emit("info", f"شروع ساخت سند برای {len(rows)} ردیف (یک سند واحد)")
        await self.session.execute(delete(DpVoucherLine).where(DpVoucherLine.batch_id == batch.id))
        await self._commit()

        project_codes = await _project_code_map(self.session)
        reader = rahkaran.RahkaranReader()
        tanhoh_codes = await reader.tanhoh_codes()
        await self._emit("info", f"{len(tanhoh_codes)} حساب تنخواه‌گردان از ai.petty_cash_balances خوانده شد (معین {settings.dp_tanhoh_moein})")
        matched_codes = list(dict.fromkeys(row.level4_code for row in rows if row.level4_code))

        await self._progress(batch, _pct(0.10), f"خواندن مانده‌ی {len(matched_codes)} شخص از راهکاران")
        balances_by_code: dict[str, dict[str, rahkaran.MoeinBalance]] = {code: {} for code in matched_codes}
        if matched_codes:
            balances_by_code = await reader.balances_many(matched_codes, target_codes)
            for code in matched_codes:
                observed = {sl: str(b.net) for sl, b in balances_by_code.get(code, {}).items()}
                await self._emit("info", f"مانده‌های «{code}»: " + (", ".join(f"{sl}={net}" for sl, net in observed.items()) if observed else "بدون مانده روی کدهای هدف"))

        await self._progress(batch, _pct(0.25), "اسکن شرح‌های حاوی شبا در کل تاریخچه‌ی اشخاص")
        descriptions_by_code: dict[str, list[str]] = {code: [] for code in matched_codes}
        if matched_codes:
            descriptions_by_code = await reader.sheba_texts_many(matched_codes, limit=5)
            found = sum(1 for texts in descriptions_by_code.values() if texts)
            await self._emit("info", f"اسکن فیلترشده (فقط ردیف‌های حاوی شبا/IR): {found} شخص ردیف شبا‌دار داشت")

        await self._progress(batch, _pct(0.40), "استخراج شبا از شرح‌ها (regex)")
        sheba_by_code: dict[str, str | None] = {}
        llm_sheba_requests: list[tuple[str, list[str]]] = []
        for code in matched_codes:
            texts = descriptions_by_code.get(code, [])
            sheba = rahkaran.extract_sheba_regex(texts)
            if sheba:
                sheba_by_code[code] = sheba
                await self._emit("info", f"شبا «{code}» با regex پیدا شد: {sheba}")
            elif texts and settings.dp_llm_assist_enabled:
                llm_sheba_requests.append((code, texts))
            else:
                sheba_by_code[code] = None
                await self._emit("warn", f"شبا «{code}» در هیچ سندی از تاریخچه‌ی شخص ثبت نشده — دستی وارد کنید" + (" (شرحی وجود نداشت)" if not texts else ""))
        if llm_sheba_requests:
            await self._progress(batch, _pct(0.55), f"استخراج شبا با هوش برای {len(llm_sheba_requests)} شخص (موازی)")
            await self._emit("info", f"پرسش مدل برای شبا‌ی {len(llm_sheba_requests)} شخص باقی‌مانده")
            gate = asyncio.Semaphore(settings.dp_llm_concurrency)

            async def one(item: tuple[str, list[str]]) -> tuple[str, str | None]:
                code, texts = item
                async with gate:
                    try:
                        return code, await rahkaran.extract_sheba_llm(texts)
                    except Exception:
                        return code, None

            for code, sheba in await asyncio.gather(*(one(item) for item in llm_sheba_requests)):
                sheba_by_code[code] = sheba
                if sheba:
                    await self._emit("info", f"شبا «{code}» با مدل استخراج و اعتبارسنجی شد: {sheba}")
                else:
                    await self._emit("warn", f"شبا «{code}»: پاسخ مدل معتبر نبود — خالی می‌ماند (پرچم sheba_missing)")

        lines: list[DpVoucherLine] = []
        line_no = 0  # runs 1..n across the WHOLE document (a split row produces two lines)
        total = len(rows)
        for index, row in enumerate(rows):
            await self._check_cancel(batch)
            row_flags = [f for f in (row.flags or []) if f in (FLAG_FUZZY, FLAG_LLM) or str(f).startswith("project_")]
            sheba = row.sheba  # manual entry wins (R10: preview-editable)
            balances: dict[str, Decimal] = {}
            if row.level4_code:
                balances = {sl: b.net for sl, b in balances_by_code.get(row.level4_code, {}).items()}
                if sheba is None:
                    sheba = sheba_by_code.get(row.level4_code)
                    if sheba is None:
                        row_flags.append("sheba_missing")
            # R5: the matching phase (`_resolve_projects`) already registered every project it could resolve,
            # so the mapping is the single source of truth here; unresolved → empty level 5 + project_no_code.
            project_code = project_codes.get(row.project_name_norm)
            decision = decide(
                DecisionInput(
                    level4_code=row.level4_code,
                    balances=balances,
                    project_code=project_code,
                    amount=row.amount,
                    is_tanhoh=row.level4_code in tanhoh_codes,
                ),
                credit_codes,
                default_moein,
                tanhoh_moein=settings.dp_tanhoh_moein,
            )
            sheba_display = rahkaran.format_sheba(sheba) if sheba else ""
            bank = rahkaran.bank_from_sheba(sheba) if sheba else None
            description = row.description or (
                f"پرداخت به حساب ({row.matched_name or row.raw_name}) "
                f"به شماره شبا ({sheba_display})"
                + (f" نزد بانک ({bank})" if bank else "")
                + f" بابت پروژه ({row.project_name})"
            )
            flags = sorted(set(row_flags) | set(decision.flags))
            for part_moein, part_amount in decision.splits:
                line_no += 1
                lines.append(
                    DpVoucherLine(
                        batch_id=batch.id,
                        row_id=row.id,
                        line_no=line_no,
                        moein_code=part_moein,
                        level4_code=decision.level4_code,
                        level5_code=decision.level5_code,
                        debit=part_amount,
                        description=description,
                        sheba=sheba,
                        flags=flags,
                        decision_trace=decision.trace,
                    )
                )
            split_note = ""
            if len(decision.splits) > 1:
                split_note = " — تقسیم: " + " + ".join(f"{moein}={amount}" for moein, amount in decision.splits)
            await self._emit(
                "info",
                f"ردیف {row.row_no} «{row.raw_name}»: معین {decision.moein_code} ({decision.trace.get('rule')})"
                + (f" سطح۴ {decision.level4_code}" if decision.level4_code else "")
                + (f" سطح۵ {decision.level5_code}" if decision.level5_code else " سطح۵ خالی")
                + split_note
                + (f" پرچم‌ها: {', '.join(flags)}" if flags else ""),
                {"row_no": row.row_no, "moein": decision.moein_code, "rule": decision.trace.get("rule")},
            )
            await self._progress(batch, _pct(0.60 + 0.35 * (index + 1) / total), f"تعیین معین و ساخت اقلام ({index + 1}/{total})")

        self.session.add_all(lines)
        debit_total = sum((line.debit for line in lines), Decimal("0"))
        batch.last_run = {
            "line_count": len(lines),
            "debit_total": str(debit_total),
            "totals_match": debit_total == batch.input_total,
        }
        batch.status = BatchStatus.READY
        await self._commit()

    # ---------------------------------------------------------------- export

async def export_batch(
    db: AsyncSession, batch_id: uuid.UUID, context: UserContext
) -> tuple[bytes, schemas.ExportCheck, str]:
    """Returns the xlsx bytes, the control sums and the batch date (for the download filename)."""
    from .export import ExportLine, build_voucher_xlsx

    batch = await _get_owned_batch(db, batch_id, context)
    lines = (
        await db.execute(
            select(DpVoucherLine)
            .where(DpVoucherLine.batch_id == batch.id)
            .order_by(DpVoucherLine.line_no)
            .options(selectinload(DpVoucherLine.row))
        )
    ).scalars().all()
    if not lines:
        raise BadRequestError("Batch has no voucher lines; run it first")

    export_lines = [
        ExportLine(
            voucher_date=line.row.voucher_date,
            line_no=line.line_no,
            moein_code=line.moein_code,
            level4_code=line.level4_code,
            level5_code=line.level5_code,
            debit=line.debit,
            description=line.description,
        )
        for line in lines
    ]
    payload = await asyncio.to_thread(build_voucher_xlsx, export_lines)
    debit_total = sum((line.debit for line in lines), Decimal("0"))
    check = schemas.ExportCheck(
        line_count=len(lines),
        debit_total=debit_total,
        input_total=batch.input_total,
        totals_match=debit_total == batch.input_total,
    )
    return payload, check, batch.created_at.date().isoformat()


# ------------------------------------------------------------------- manual fixes

async def preview_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.PreviewResponse:
    """Deprecated sync preview kept for tests/tools: runs the same ladder synchronously (no events)."""
    await enforce_quota(context.user)
    runner = _JobRunner(db, batch_id, _JobUser(context.id, context.is_admin), "preview")
    batch = await runner._load_batch()  # noqa: SLF001 - internal API reuse for tests
    if _job_running(batch_id):
        raise ConflictError("A job is already running for this batch")
    with usage_scope(context.id, "dp"):
        await runner._preview(batch)  # noqa: SLF001
    await db.commit()
    rows = (
        await db.execute(select(DpRow).where(DpRow.batch_id == batch_id).order_by(DpRow.row_no))
    ).scalars().all()
    project_codes = await _project_code_map(db)
    return schemas.PreviewResponse(
        batch_id=batch_id,
        status=batch.status.value,
        rows=[_row_read(row, project_codes) for row in rows],
    )


async def update_row(
    db: AsyncSession, batch_id: uuid.UUID, row_id: uuid.UUID, payload: schemas.RowUpdate, context: UserContext
) -> schemas.RowRead:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        raise ConflictError("A job is running for this batch; wait or cancel it first")
    row = (
        await db.execute(select(DpRow).where(DpRow.id == row_id, DpRow.batch_id == batch.id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Row not found")

    if payload.accept_suggestion:
        if not row.suggested_level4_code:
            raise BadRequestError("No LLM suggestion stored for this row")
        row.level4_code = row.suggested_level4_code
        row.matched_name = row.suggested_name
        row.match_source = "llm"
        row.suggested_level4_code = None
        row.suggested_name = None
    elif payload.level4_code is not None:
        row.level4_code = payload.level4_code.strip()
        row.match_source = "manual"
        row.confirmed = True  # the user supplied the code — inherently human-confirmed
        if payload.matched_name:
            row.matched_name = payload.matched_name.strip()
    elif payload.matched_name and row.level4_code:
        row.matched_name = payload.matched_name.strip()

    sheba = _clean_sheba(payload.sheba)
    if payload.sheba and sheba is None:
        raise BadRequestError("Invalid sheba format")
    if sheba is not None:
        row.sheba = sheba
    if payload.description is not None:
        row.description = payload.description.strip() or None
    if payload.confirm_match or payload.accept_suggestion:
        row.confirmed = True
    await db.commit()

    project_codes = await _project_code_map(db)
    return _row_read(row, project_codes)


async def save_alias(
    db: AsyncSession, batch_id: uuid.UUID, payload: schemas.AliasCreate, context: UserContext
) -> schemas.AliasRead:
    batch = await _get_owned_batch(db, batch_id, context)
    alias_norm = norm_key(payload.alias)
    if not alias_norm:
        raise BadRequestError("Alias normalizes to empty text")
    alias = (
        await db.execute(select(DpPersonAlias).where(DpPersonAlias.alias_norm == alias_norm))
    ).scalar_one_or_none()
    if alias is None:
        alias = DpPersonAlias(alias_norm=alias_norm)
        db.add(alias)
    alias.level4_code = payload.level4_code.strip()
    alias.person_name = payload.person_name.strip()
    alias.confirmed_by = context.id
    await db.commit()
    await db.refresh(alias)
    return schemas.AliasRead.model_validate(alias)


# ------------------------------------------------------------------- project codes

async def list_project_codes(db: AsyncSession) -> list[schemas.ProjectCodeRead]:
    await seed_project_codes(db)
    await db.commit()
    rows = (await db.execute(select(DpProjectCode).order_by(DpProjectCode.project_name_norm))).scalars().all()
    return [schemas.ProjectCodeRead.model_validate(r) for r in rows]


async def create_project_code(db: AsyncSession, payload: schemas.ProjectCodeCreate) -> schemas.ProjectCodeRead:
    name_norm = norm_key(payload.project_name)
    if not name_norm:
        raise BadRequestError("Project name normalizes to empty text")
    existing = (
        await db.execute(select(DpProjectCode).where(DpProjectCode.project_name_norm == name_norm))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("Project code mapping already exists")
    row = DpProjectCode(project_name_norm=name_norm, code=payload.code.strip(), enabled=payload.enabled)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return schemas.ProjectCodeRead.model_validate(row)


async def update_project_code(
    db: AsyncSession, code_id: uuid.UUID, payload: schemas.ProjectCodeUpdate
) -> schemas.ProjectCodeRead:
    row = (await db.execute(select(DpProjectCode).where(DpProjectCode.id == code_id))).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Project code mapping not found")
    if payload.code is not None:
        row.code = payload.code.strip()
    if payload.enabled is not None:
        row.enabled = payload.enabled
    await db.commit()
    await db.refresh(row)
    return schemas.ProjectCodeRead.model_validate(row)


# ------------------------------------------------------------------- deprecated sync run (tests)

async def run_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.RunResult:
    """Deprecated sync run kept for tests/tools: runs the same job body synchronously (no events)."""
    await enforce_quota(context.user)
    if _job_running(batch_id):
        raise ConflictError("A job is already running for this batch")
    runner = _JobRunner(db, batch_id, _JobUser(context.id, context.is_admin), "run")
    batch = await runner._load_batch()  # noqa: SLF001
    if not batch.rows:
        raise BadRequestError("Batch has no rows")
    batch.status = BatchStatus.PROCESSING
    await db.commit()
    with usage_scope(context.id, "dp"):
        await runner._run_voucher(batch)  # noqa: SLF001
    await db.commit()
    lines = (
        await db.execute(select(DpVoucherLine).where(DpVoucherLine.batch_id == batch_id).order_by(DpVoucherLine.line_no))
    ).scalars().all()
    debit_total = sum((line.debit for line in lines), Decimal("0"))
    return schemas.RunResult(
        batch_id=batch_id,
        status=batch.status.value,
        line_count=len(lines),
        debit_total=debit_total,
        totals_match=debit_total == batch.input_total,
    )
