"""Daily-expenses flow: transcript (voice/text) → analyse (model + deterministic numbers + matching) → review →
run (Rahkaran balances + decision engine) → one Rahkaran voucher (xlsx).

Same conventions as daily payments: the service commits, access is `can_use_daily_payments` (an independent delegated
permission, checked again here), a batch is visible to its creator and admins only, analyse/run are BACKGROUND JOBS whose
state lives on `de_batches` + `de_job_events` (poll, cancel, survive a refresh), model usage is metered to the creator
(purpose `de`), person names / amounts live in the DB and job events only — never in logs.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.text_normalization import norm_key
from app.features.daily_payments import rahkaran
from app.features.daily_payments.models import DpPersonAlias
from app.features.technical_office.jalali import to_jalali
from app.features.usage.service import enforce_quota, usage_scope
from app.providers.stt_provider import get_stt_provider

from . import catalog as catalog_mod
from . import agent as agent_mod
from . import extraction, matching, schemas
from .grounding import build_grounding
from .decision import EntryInput, PersonLedger, decide_voucher, is_balanced
from .descriptions import DescEntry, header_description, line_description
from .models import (
    STATUS_ANALYZED,
    STATUS_ANALYZING,
    STATUS_DRAFT,
    STATUS_FAILED,
    STATUS_PROCESSING,
    STATUS_READY,
    DeBatch,
    DeEntry,
    DeExpenseAlias,
    DeExpenseMoein,
    DeJobEvent,
    DeVoucherLine,
)
from .reader import ExpenseReader

logger = logging.getLogger(__name__)

_jobs: dict[uuid.UUID, asyncio.Task] = {}
JOB_RUNNING, JOB_DONE, JOB_FAILED, JOB_CANCELLED = "running", "done", "failed", "cancelled"


def _check_access(context: UserContext) -> None:
    if not context.can_use_daily_payments:
        raise ForbiddenError("Daily-payments access is required for this action")


async def _get_owned_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> DeBatch:
    _check_access(context)
    batch = (await db.execute(select(DeBatch).where(DeBatch.id == batch_id))).scalar_one_or_none()
    if batch is None or (batch.created_by != context.id and not context.is_admin):
        raise NotFoundError("Batch not found")  # no existence leak for other users' batches
    return batch


def _job_running(batch_id: uuid.UUID) -> bool:
    task = _jobs.get(batch_id)
    return task is not None and not task.done()


# ------------------------------------------------------------------- catalog / alias memory

async def seed_catalog(db: AsyncSession) -> None:
    """Idempotent lazy seed of the expense-moein catalog (inside the caller's transaction)."""
    count = (await db.execute(select(func.count()).select_from(DeExpenseMoein))).scalar_one()
    if count:
        return
    db.add_all(
        DeExpenseMoein(sl_code=m.code, title=m.title, short_label=m.label, l5_kind=m.l5_kind, enabled=m.enabled, sort_order=i)
        for i, m in enumerate(catalog_mod.SEED)
    )
    await db.flush()


async def _catalog_map(db: AsyncSession) -> dict[str, DeExpenseMoein]:
    await seed_catalog(db)
    rows = (await db.execute(select(DeExpenseMoein).order_by(DeExpenseMoein.sort_order))).scalars().all()
    return {r.sl_code: r for r in rows}


def _seeds_of(catalog: dict[str, DeExpenseMoein]) -> list[catalog_mod.MoeinSeed]:
    return [catalog_mod.MoeinSeed(r.sl_code, r.title, r.short_label, r.l5_kind, r.enabled) for r in catalog.values()]


async def _person_alias_map(db: AsyncSession) -> dict[str, rahkaran.DlCandidate]:
    rows = (await db.execute(select(DpPersonAlias))).scalars().all()
    return {
        r.alias_norm: rahkaran.DlCandidate(
            dl_code=r.level4_code, dl_title=r.person_name, title_norm=r.alias_norm, head_norm=r.alias_norm,
            tokens=frozenset(norm_key(r.person_name).split()),
        )
        for r in rows
    }


async def _expense_alias_map(db: AsyncSession) -> dict[str, str]:
    rows = (await db.execute(select(DeExpenseAlias))).scalars().all()
    return {r.keyword_norm: r.sl_code for r in rows}


# ------------------------------------------------------------------- derived voucher fields

def _desc_entry(e: DeEntry, catalog: dict[str, DeExpenseMoein]) -> DescEntry:
    moein = catalog.get(e.expense_moein or "")
    return DescEntry(
        count=e.invoice_count or 1,
        label=(moein.short_label if moein else (e.category_text or "")),
        items=list(e.items or []),
        vendor=(e.vendor_matched_name or e.vendor),  # the account title found in Rahkaran wins over the spoken name
        date=None if "date_defaulted" in (e.flags or []) else e.entry_date,  # a date nobody spoke is not written
        invoice_number=e.invoice_number,
        payee=(e.payee_name or e.matched_name or "").strip(),
    )


def derive_fields(batch: DeBatch, entries: list[DeEntry], catalog: dict[str, DeExpenseMoein]) -> None:
    """Voucher date / sub-number / header / total / warnings from the invoices. Fields the user typed by hand
    (`batch.overrides`) are left alone. Rules: the voucher is dated with the last voucher (by «عطف» serial) already in Rahkaran
    (`batch.rahkaran_last_date` = the last «سند عطف»; the invoice dates only go into the line descriptions — if the ledger could not be read
    the LAST invoice's date is the stopgap, with a warning); «شماره فرعی» = the ناسین document number (the last one
    when several differ)."""
    overrides = set(batch.overrides or [])
    warnings: list[dict] = []
    ordered = sorted(entries, key=lambda e: e.entry_no)
    dated = [e for e in ordered if e.entry_date]
    if "voucher_date" not in overrides:
        batch.voucher_date = batch.rahkaran_last_date or (dated[-1].entry_date if dated else None)
        if ordered and not batch.rahkaran_last_date and batch.voucher_date:
            warnings.append({"code": "voucher_date_from_invoice", "voucher_date": batch.voucher_date})
    numbers = [e.doc_number for e in ordered if e.doc_number]
    if "sub_number" not in overrides:
        batch.sub_number = numbers[-1] if numbers else None
    if len(set(numbers)) > 1:
        warnings.append({"code": "multiple_doc_numbers", "numbers": list(dict.fromkeys(numbers))})
    if "header_description" not in overrides:
        batch.header_description = header_description([_desc_entry(e, catalog) for e in ordered]) if ordered else None
    batch.input_total = sum((e.amount or Decimal("0") for e in ordered), Decimal("0"))
    if any(e.amount is None for e in ordered):
        warnings.append({"code": "entries_missing_amount", "entries": [e.entry_no for e in ordered if e.amount is None]})
    if any("date_defaulted" in (e.flags or []) for e in ordered):
        warnings.append({"code": "date_defaulted"})
    warnings.extend(w for w in (batch.warnings or []) if isinstance(w, dict) and w.get("code") == "ignored_fragments")
    batch.warnings = warnings


async def _load_entries(db: AsyncSession, batch_id: uuid.UUID) -> list[DeEntry]:
    return list((await db.execute(select(DeEntry).where(DeEntry.batch_id == batch_id).order_by(DeEntry.entry_no))).scalars().all())


# ------------------------------------------------------------------- CRUD

def _batch_read(batch: DeBatch, entry_count: int = 0, line_count: int = 0) -> schemas.BatchRead:
    data = schemas.BatchRead.model_validate(batch)
    data.entry_count, data.line_count = entry_count, line_count
    return data


async def create_batch(db: AsyncSession, payload: schemas.BatchCreate, context: UserContext) -> schemas.BatchDetail:
    _check_access(context)
    text = (payload.transcript or "").strip()
    _check_transcript_size(text)
    batch = DeBatch(
        id=uuid.uuid4(),
        transcript=text,
        clips=[{"seq": 1, "kind": "text", "chars": len(text)}] if text else [],
        default_project_name=(payload.default_project_name or "").strip() or None,
        created_by=context.id,
    )
    db.add(batch)
    await seed_catalog(db)
    await db.commit()
    return await get_batch(db, batch.id, context)


def _check_transcript_size(text: str) -> None:
    limit = get_settings().de_max_transcript_chars
    if len(text) > limit:
        raise BadRequestError(f"Transcript is too long (limit {limit} characters)")


async def list_batches(db: AsyncSession, context: UserContext, limit: int = 50, offset: int = 0) -> schemas.BatchPage:
    _check_access(context)
    query = select(DeBatch)
    count_query = select(func.count()).select_from(DeBatch)
    if not context.is_admin:
        query = query.where(DeBatch.created_by == context.id)
        count_query = count_query.where(DeBatch.created_by == context.id)
    batches = (await db.execute(query.order_by(DeBatch.created_at.desc(), DeBatch.id).limit(limit).offset(offset))).scalars().all()
    ids = [b.id for b in batches]
    entry_counts = dict((await db.execute(select(DeEntry.batch_id, func.count()).where(DeEntry.batch_id.in_(ids)).group_by(DeEntry.batch_id))).all()) if ids else {}
    line_counts = dict((await db.execute(select(DeVoucherLine.batch_id, func.count()).where(DeVoucherLine.batch_id.in_(ids)).group_by(DeVoucherLine.batch_id))).all()) if ids else {}
    total = (await db.execute(count_query)).scalar_one()
    return schemas.BatchPage(items=[_batch_read(b, entry_counts.get(b.id, 0), line_counts.get(b.id, 0)) for b in batches], total=total)


async def get_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.BatchDetail:
    batch = await _get_owned_batch(db, batch_id, context)
    entries = await _load_entries(db, batch.id)
    lines = (await db.execute(select(DeVoucherLine).where(DeVoucherLine.batch_id == batch.id).order_by(DeVoucherLine.line_no))).scalars().all()
    detail = schemas.BatchDetail(**_batch_read(batch, len(entries), len(lines)).model_dump())
    detail.entries = [schemas.EntryRead.model_validate(e) for e in entries]
    detail.lines = [schemas.LineRead.model_validate(l) for l in lines]
    return detail


async def update_batch(db: AsyncSession, batch_id: uuid.UUID, payload: schemas.BatchUpdate, context: UserContext) -> schemas.BatchDetail:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        raise ConflictError("A job is running for this batch; wait or cancel it first")
    fields = payload.model_fields_set
    if "transcript" in fields and payload.transcript is not None:
        _check_transcript_size(payload.transcript)
        batch.transcript = payload.transcript.strip()
        batch.clips = [*(batch.clips or []), {"seq": len(batch.clips or []) + 1, "kind": "edit", "chars": len(batch.transcript)}]
    if "default_project_name" in fields:
        batch.default_project_name = (payload.default_project_name or "").strip() or None
    overrides = set(batch.overrides or [])
    for name in ("voucher_date", "sub_number", "header_description"):
        if name in fields:
            value = getattr(payload, name)
            if value is None or value == "":
                overrides.discard(name)  # clearing a field hands it back to the derivation
            else:
                setattr(batch, name, value.strip())
                overrides.add(name)
    batch.overrides = sorted(overrides)
    entries = await _load_entries(db, batch.id)
    derive_fields(batch, entries, await _catalog_map(db))
    await _invalidate_lines(db, batch)
    await db.commit()
    return await get_batch(db, batch.id, context)


async def _invalidate_lines(db: AsyncSession, batch: DeBatch) -> None:
    """Edits after a run make the stored voucher lines stale → drop them (export needs a fresh run)."""
    if batch.status == STATUS_READY:
        await db.execute(delete(DeVoucherLine).where(DeVoucherLine.batch_id == batch.id))
        batch.status = STATUS_ANALYZED
        batch.last_run = None


async def append_voice(
    db: AsyncSession, batch_id: uuid.UUID, wav_bytes: bytes, duration_seconds: float, context: UserContext
) -> schemas.VoiceResult:
    """Transcribes one clip with the shared STT service and APPENDS it to the batch transcript."""
    batch = await _get_owned_batch(db, batch_id, context)
    await enforce_quota(context.user)
    if _job_running(batch_id):
        raise ConflictError("A job is running for this batch; wait or cancel it first")
    provider = get_stt_provider()
    try:
        text = await provider.transcribe(wav_bytes)
    finally:
        await provider.aclose()
    if not text.strip():
        raise BadRequestError("No speech was recognised in the recording")
    merged = (batch.transcript + "\n" + text).strip() if batch.transcript else text.strip()
    _check_transcript_size(merged)
    batch.transcript = merged
    batch.clips = [*(batch.clips or []), {"seq": len(batch.clips or []) + 1, "kind": "voice",
                                         "duration_seconds": round(duration_seconds, 1), "chars": len(text)}]
    await db.commit()
    await db.refresh(batch)
    return schemas.VoiceResult(batch=_batch_read(batch), added_text=text.strip())


# ------------------------------------------------------------------- entries (manual fixes)

def _drop_flags(flags: list, *names: str) -> list:
    return [f for f in (flags or []) if f not in names]


async def update_entry(
    db: AsyncSession, batch_id: uuid.UUID, entry_id: uuid.UUID, payload: schemas.EntryUpdate, context: UserContext
) -> schemas.EntryRead:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        raise ConflictError("A job is running for this batch; wait or cancel it first")
    entry = (await db.execute(select(DeEntry).where(DeEntry.id == entry_id, DeEntry.batch_id == batch.id))).scalar_one_or_none()
    if entry is None:
        raise NotFoundError("Entry not found")
    catalog = await _catalog_map(db)
    fields = payload.model_fields_set
    flags = list(entry.flags or [])
    previous_vendor = entry.vendor

    for name in ("payee_name", "project_name", "category_text", "vendor", "invoice_number", "entry_date", "doc_number"):
        if name in fields:
            value = getattr(payload, name)
            setattr(entry, name, value.strip() if isinstance(value, str) and value.strip() else None)
    if "payee_name" in fields:
        entry.payee_norm = norm_key(entry.payee_name or "")
    if "project_name" in fields:
        entry.project_norm = norm_key(entry.project_name or "")
    if "vendor" in fields and (entry.vendor or None) != (previous_vendor or None):
        # a different shop was typed → the old account no longer applies (re-set below if the user supplied one)
        entry.vendor_code = entry.vendor_matched_name = None
        flags = _drop_flags(flags, "vendor_unmatched", "vendor_fuzzy_match", "vendor_evidence_match")
    if "vendor_code" in fields:
        code = (payload.vendor_code or "").strip()
        entry.vendor_code = code or None
        entry.vendor_matched_name = (payload.vendor_matched_name or "").strip() or None if code else None
        flags = _drop_flags(flags, "vendor_unmatched", "vendor_fuzzy_match", "vendor_evidence_match")
        if entry.vendor_code and payload.remember_vendor and norm_key(entry.vendor or ""):
            alias_key = norm_key(entry.vendor or "")
            alias = (await db.execute(select(DpPersonAlias).where(DpPersonAlias.alias_norm == alias_key))).scalar_one_or_none()
            if alias is None:
                alias = DpPersonAlias(alias_norm=alias_key)
                db.add(alias)
            alias.level4_code, alias.person_name = entry.vendor_code, entry.vendor_matched_name or entry.vendor_code
            alias.confirmed_by = context.id
    elif payload.confirm_vendor:
        flags = _drop_flags(flags, "vendor_fuzzy_match", "vendor_evidence_match")
    if "items" in fields and payload.items is not None:
        entry.items = [i.strip() for i in payload.items if i and i.strip()][:6]
    if "invoice_count" in fields and payload.invoice_count:
        entry.invoice_count = payload.invoice_count
    if "amount" in fields and payload.amount is not None:
        entry.amount = payload.amount
        flags = _drop_flags(flags, "amount_missing", "amount_mismatch", "amount_from_model")
    if "entry_date" in fields and entry.entry_date:
        flags = _drop_flags(flags, "date_unreadable", "date_inherited", "date_defaulted", "year_assumed")
    if "doc_number" in fields and entry.doc_number:
        flags = _drop_flags(flags, "doc_number_invalid", "doc_number_ambiguous")
    if "description" in fields:
        entry.description = (payload.description or "").strip() or None

    if payload.expense_moein:
        code = payload.expense_moein.strip()
        if code not in catalog or not catalog[code].enabled:
            raise BadRequestError("Unknown or disabled expense moein")
        entry.expense_moein, entry.expense_source = code, "manual"
        flags = _drop_flags(flags, "expense_unclassified", "expense_low_confidence")
        if payload.remember_category and entry.category_text:
            key = catalog_mod.keyword_norm(entry.category_text)
            alias = (await db.execute(select(DeExpenseAlias).where(DeExpenseAlias.keyword_norm == key))).scalar_one_or_none()
            if alias is None:
                alias = DeExpenseAlias(keyword_norm=key, sl_code=code)
                db.add(alias)
            alias.sl_code, alias.confirmed_by = code, context.id

    if payload.accept_suggestion:
        if not entry.suggested_level4_code:
            raise BadRequestError("No person suggestion stored for this entry")
        entry.level4_code, entry.matched_name = entry.suggested_level4_code, entry.suggested_name
        entry.match_source, entry.confirmed = "llm", True
        entry.suggested_level4_code = entry.suggested_name = None
        flags = _drop_flags(flags, "person_unmatched", "llm_match", "agent_suggestion")
    elif payload.level4_code:
        entry.level4_code, entry.match_source, entry.confirmed = payload.level4_code.strip(), "manual", True
        if payload.matched_name:
            entry.matched_name = payload.matched_name.strip()
        flags = _drop_flags(flags, "person_unmatched", "llm_match", "evidence_match", "fuzzy_match", "list_match", "skeleton_match", "agent_match", "agent_suggestion")
    elif payload.matched_name and entry.level4_code:
        entry.matched_name = payload.matched_name.strip()
    if payload.confirm_match:
        entry.confirmed = True

    if payload.accept_project_suggestion:
        if not entry.suggested_project_code:
            raise BadRequestError("No project suggestion stored for this entry")
        entry.project_code, entry.project_name = entry.suggested_project_code, entry.suggested_project_name
        entry.project_norm = norm_key(entry.project_name or "")
        entry.suggested_project_code = entry.suggested_project_name = None
        flags = _drop_flags(flags, "project_no_code", "project_suggested_from_history", "project_ambiguous", "project_suggested", "project_agent", "project_agent_suggestion")
    elif payload.project_code:
        entry.project_code = payload.project_code.strip()
        entry.suggested_project_code = entry.suggested_project_name = None
        flags = _drop_flags(flags, "project_no_code", "project_suggested_from_history", "project_ambiguous", "project_suggested", "project_agent", "project_agent_suggestion")

    entry.flags = sorted(set(flags))
    entries = await _load_entries(db, batch.id)
    derive_fields(batch, entries, catalog)
    await _invalidate_lines(db, batch)
    await db.commit()
    await db.refresh(entry)
    return schemas.EntryRead.model_validate(entry)


async def delete_entry(db: AsyncSession, batch_id: uuid.UUID, entry_id: uuid.UUID, context: UserContext) -> None:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        raise ConflictError("A job is running for this batch; wait or cancel it first")
    entry = (await db.execute(select(DeEntry).where(DeEntry.id == entry_id, DeEntry.batch_id == batch.id))).scalar_one_or_none()
    if entry is None:
        raise NotFoundError("Entry not found")
    await db.delete(entry)
    await db.flush()
    entries = await _load_entries(db, batch.id)
    derive_fields(batch, entries, await _catalog_map(db))
    await _invalidate_lines(db, batch)
    await db.commit()


async def save_alias(db: AsyncSession, payload: schemas.AliasCreate, context: UserContext) -> schemas.AliasRead:
    """Person-name memory shared with daily payments (`dp_person_aliases`)."""
    _check_access(context)
    alias_norm = norm_key(payload.alias)
    if not alias_norm:
        raise BadRequestError("Alias normalizes to empty text")
    alias = (await db.execute(select(DpPersonAlias).where(DpPersonAlias.alias_norm == alias_norm))).scalar_one_or_none()
    if alias is None:
        alias = DpPersonAlias(alias_norm=alias_norm)
        db.add(alias)
    alias.level4_code, alias.person_name, alias.confirmed_by = payload.level4_code.strip(), payload.person_name.strip(), context.id
    await db.commit()
    await db.refresh(alias)
    return schemas.AliasRead.model_validate(alias)


async def list_moeins(db: AsyncSession, context: UserContext) -> list[schemas.ExpenseMoeinRead]:
    _check_access(context)
    catalog = await _catalog_map(db)
    await db.commit()
    return [schemas.ExpenseMoeinRead.model_validate(m) for m in catalog.values()]


async def update_moein(db: AsyncSession, sl_code: str, payload: schemas.ExpenseMoeinUpdate, context: UserContext) -> schemas.ExpenseMoeinRead:
    _check_access(context)
    catalog = await _catalog_map(db)
    moein = catalog.get(sl_code)
    if moein is None:
        raise NotFoundError("Expense moein not found")
    if payload.short_label is not None and payload.short_label.strip():
        moein.short_label = payload.short_label.strip()
    if payload.l5_kind is not None:
        moein.l5_kind = payload.l5_kind
    if payload.enabled is not None:
        moein.enabled = payload.enabled
    await db.commit()
    return schemas.ExpenseMoeinRead.model_validate(moein)


# ------------------------------------------------------------------- jobs

@dataclass
class _JobUser:
    id: uuid.UUID
    is_admin: bool


class _JobCancelled(Exception):
    pass


async def job_state(db: AsyncSession, batch_id: uuid.UUID, context: UserContext, after_seq: int = 0) -> schemas.JobState:
    batch = await _get_owned_batch(db, batch_id, context)
    events = (
        await db.execute(
            select(DeJobEvent).where(DeJobEvent.batch_id == batch_id, DeJobEvent.seq > after_seq).order_by(DeJobEvent.seq).limit(500)
        )
    ).scalars().all()
    return schemas.JobState(
        batch_id=batch.id, job_type=batch.job_type, job_state=batch.job_state, progress=batch.job_progress,
        stage=batch.job_stage, cancel_requested=batch.cancel_requested, status=batch.status, last_run=batch.last_run,
        events=[schemas.JobEvent.model_validate(e) for e in events],
    )


def _run_blockers(entries: list[DeEntry]) -> list[str]:
    problems: list[str] = []
    if not entries:
        problems.append("هیچ فاکتوری وجود ندارد؛ ابتدا تحلیل کنید")
    for e in entries:
        if e.amount is None or e.amount <= 0:
            problems.append(f"فاکتور {e.entry_no}: مبلغ مشخص نیست")
        if not e.expense_moein:
            problems.append(f"فاکتور {e.entry_no}: نوع هزینه (معین) تعیین نشده")
    return problems


async def _start_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext, kind: str) -> schemas.JobState:
    _check_access(context)
    await enforce_quota(context.user)
    if _job_running(batch_id):
        raise ConflictError("A job is already running for this batch")
    batch = await _get_owned_batch(db, batch_id, context)
    if kind == "analyze":
        if not (batch.transcript or "").strip():
            raise BadRequestError("The batch has no transcript yet")
    else:
        entries = await _load_entries(db, batch.id)
        problems = _run_blockers(entries)
        if problems:
            raise BadRequestError("; ".join(problems[:10]))
        if not batch.voucher_date:
            raise BadRequestError("تاریخ سند مشخص نیست؛ تاریخ فاکتورها را وارد کنید")
    await db.execute(delete(DeJobEvent).where(DeJobEvent.batch_id == batch_id))
    batch.job_type, batch.job_state, batch.job_progress = kind, JOB_RUNNING, 0
    batch.job_stage, batch.cancel_requested = "در صف اجرا", False
    batch.status = STATUS_ANALYZING if kind == "analyze" else STATUS_PROCESSING
    await db.commit()
    task = asyncio.create_task(_job_task(batch_id, kind, _JobUser(context.id, context.is_admin)))
    _jobs[batch_id] = task
    task.add_done_callback(lambda _t: _jobs.pop(batch_id, None))
    return await job_state(db, batch_id, context)


async def start_analyze_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    return await _start_job(db, batch_id, context, "analyze")


async def start_run_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    return await _start_job(db, batch_id, context, "run")


async def cancel_job(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.JobState:
    batch = await _get_owned_batch(db, batch_id, context)
    if _job_running(batch_id):
        batch.cancel_requested = True
        await db.commit()
    return await job_state(db, batch_id, context)


async def _job_task(batch_id: uuid.UUID, kind: str, user: _JobUser) -> None:
    try:
        async with async_session_factory() as session:
            await _JobRunner(session, batch_id, user, kind).run()
    except Exception as exc:  # noqa: BLE001 - recorded on the batch, never surfaced raw
        logger.warning("daily-expenses %s job failed: %s", kind, type(exc).__name__)


class _JobRunner:
    def __init__(self, session: AsyncSession, batch_id: uuid.UUID, user: _JobUser, kind: str) -> None:
        self.session, self.batch_id, self.user, self.kind, self.seq = session, batch_id, user, kind, 0

    async def _load_batch(self) -> DeBatch:
        batch = (await self.session.execute(select(DeBatch).where(DeBatch.id == self.batch_id))).scalar_one_or_none()
        if batch is None:
            raise NotFoundError("Batch not found")
        if batch.created_by != self.user.id and not self.user.is_admin:
            raise ForbiddenError()
        return batch

    async def emit(self, level: str, message: str, detail: dict | None = None) -> None:
        self.seq += 1
        self.session.add(DeJobEvent(batch_id=self.batch_id, seq=self.seq, level=level, message=message, detail=detail or {}))

    async def _progress(self, batch: DeBatch, pct: int, stage: str) -> None:
        batch.job_progress = max(batch.job_progress, pct)
        batch.job_stage = stage
        await self.session.commit()

    async def _check_cancel(self, batch: DeBatch) -> None:
        await self.session.refresh(batch, attribute_names=["cancel_requested"])
        if batch.cancel_requested:
            raise _JobCancelled()

    async def _end(self, state: str, stage: str, status: str | None = None) -> None:
        batch = await self._load_batch()
        batch.job_state, batch.job_stage, batch.cancel_requested = state, stage, False
        if state == JOB_DONE:
            batch.job_progress = 100
        if status:
            batch.status = status
        await self.session.commit()

    async def run(self) -> None:
        batch = await self._load_batch()
        try:
            with usage_scope(self.user.id, "de"):
                if self.kind == "analyze":
                    await self._analyze(batch)
                else:
                    await self._run_voucher(batch)
            await self._check_cancel(batch)
            await self._end(JOB_DONE, "تمام شد", STATUS_ANALYZED if self.kind == "analyze" else STATUS_READY)
        except _JobCancelled:
            await self.session.rollback()
            if self.kind == "run":  # a cancelled run must not leave half-trusted lines behind
                await self.session.execute(delete(DeVoucherLine).where(DeVoucherLine.batch_id == self.batch_id))
            await self.emit("warn", "اجرای کار توسط کاربر لغو شد")
            await self._end(JOB_CANCELLED, "لغو شد توسط کاربر", await self._fallback_status())
        except BadRequestError as exc:
            await self.session.rollback()
            message = exc.detail if isinstance(exc.detail, str) else "خطای ورودی"
            await self.emit("error", f"خطا: {message}")
            await self._end(JOB_FAILED, f"خطا: {message}", await self._fallback_status(failed=True))
        except Exception as exc:  # noqa: BLE001
            await self.session.rollback()
            await self.emit("error", f"خطای غیرمنتظره: {type(exc).__name__}")
            await self._end(JOB_FAILED, f"خطا: {type(exc).__name__}", await self._fallback_status(failed=True))

    async def _fallback_status(self, failed: bool = False) -> str:
        """Where the batch goes back to when a job doesn't finish: analysed if it has invoices, else draft."""
        has_entries = (await self.session.execute(select(DeEntry.id).where(DeEntry.batch_id == self.batch_id).limit(1))).scalar_one_or_none()
        if self.kind == "run" and failed:
            return STATUS_FAILED
        return STATUS_ANALYZED if has_entries else (STATUS_FAILED if failed else STATUS_DRAFT)

    # ---------------------------------------------------------------- analyse

    async def _analyze(self, batch: DeBatch) -> None:
        settings = get_settings()
        await self.emit("info", "شروع تحلیل متن: تمیزکاری با مدل → تبدیل قطعی اعداد/تاریخ → تطبیق شخص و پروژه → نوع هزینه")
        await self._progress(batch, 3, "بارگذاری فهرست معین‌های هزینه")
        catalog = await _catalog_map(self.session)
        seeds = _seeds_of(catalog)
        await self._check_cancel(batch)

        await self._progress(batch, 6, "دریافت اشخاص و تنخواه‌دارها از راهکاران")
        reader = ExpenseReader()
        candidates = await reader.candidates()
        tanhoh = await reader.tanhoh_codes()
        grounding = await build_grounding(self.session, reader)
        batch.rahkaran_last_date = await reader.last_voucher_date()
        await self.emit("info", f"آخرین سند ثبت‌شده در راهکاران: {batch.rahkaran_last_date or 'نامشخص'} (تاریخ سند جدید)")
        await self.emit("info", f"{len(candidates)} شخص/شرکت فعال · {len(grounding.holders)} تنخواه‌دار · {len(grounding.projects)} پروژه‌ی ثبت‌شده به مدل معرفی شد")
        await self._check_cancel(batch)

        await self._progress(batch, 10, "تمیزکاری و تقسیم متن به فاکتورها با مدل")
        raw = await extraction.extract(batch.transcript, seeds, grounding.prompt_block())
        if not raw.invoices:
            raise BadRequestError("مدل هیچ فاکتوری در متن پیدا نکرد؛ متن را بررسی کنید")
        if len(raw.invoices) > settings.de_max_entries:
            raise BadRequestError(f"Too many invoices (limit is {settings.de_max_entries})")
        await self.emit("info", f"مدل {len(raw.invoices)} فاکتور از متن بیرون کشید")
        for fragment in raw.ignored[:10]:
            await self.emit("warn", f"تکه‌ی نادیده‌گرفته‌شده (احتمالاً صدای پس‌زمینه): «{fragment}»")
        for note in raw.notes[:5]:
            await self.emit("warn", f"یادداشت مدل: {note}")
        await self._check_cancel(batch)

        today_year = to_jalali(date.today())[0]
        resolved = extraction.resolve(raw, today_year)
        top_doc = None
        if raw.doc_number_words:
            from . import numbers_fa

            top_doc = numbers_fa.parse_doc_number(raw.doc_number_words)
        await self.session.execute(delete(DeVoucherLine).where(DeVoucherLine.batch_id == batch.id))
        await self.session.execute(delete(DeEntry).where(DeEntry.batch_id == batch.id))
        llm_codes: dict[int, tuple[str | None, str]] = {}
        entries: list[DeEntry] = []
        for index, item in enumerate(resolved, start=1):
            doc_number = item.doc_number or (top_doc.value if top_doc and top_doc.value else None)
            flags = list(item.flags)
            entry = DeEntry(
                id=uuid.uuid4(), batch_id=batch.id, entry_no=index, source_text=item.raw.source or None,
                payee_name=item.payee, payee_norm=norm_key(item.payee or ""),
                project_name=item.project, project_norm=norm_key(item.project or ""),
                category_text=item.raw.category, items=item.raw.items, vendor=item.raw.vendor,
                invoice_count=item.raw.count, invoice_number=item.raw.invoice_number, amount=item.amount,
                amount_text=item.raw.amount_words or None, entry_date=item.entry_date, date_text=item.raw.date_words,
                doc_number=doc_number, doc_number_text=item.raw.doc_number_words or raw.doc_number_words,
                flags=flags,
            )
            entries.append(entry)
            llm_codes[index] = (item.raw.expense_code, item.raw.confidence)
        self._fill_missing_dates(entries, today_year)
        self.session.add_all(entries)
        await self.session.flush()
        await self.emit("info", "اعداد، تاریخ‌ها و شماره‌ی سند با parser قطعی تبدیل شدند")
        await self._progress(batch, 35, "بارگذاری حافظه‌ی تطبیق")

        aliases = await _person_alias_map(self.session)
        await self.emit("info", f"{len(aliases)} نام مستعار ذخیره")
        titles = {e.payee_norm: item.payee_title for e, item in zip(entries, resolved) if e.payee_norm and item.payee_title}
        await self._check_cancel(batch)

        await self._progress(batch, 42, "تطبیق نام اشخاص")
        unresolved = await matching.resolve_payees(
            entries, candidates, aliases, self.emit, titles=titles, tanhoh=tanhoh, defer_llm=settings.de_agent_enabled
        )
        await matching.resolve_vendors(
            entries, candidates, aliases, self.emit, reader=reader, exclude_codes=set(tanhoh) | {e.level4_code for e in entries if e.level4_code}
        )
        await self._progress(batch, 55, "تطبیق پروژه‌ها")
        await matching.resolve_projects(self.session, entries, batch.default_project_name, reader, self.emit)
        await self._check_cancel(batch)

        if settings.de_agent_enabled and (unresolved or agent_mod.unresolved_projects(entries)):
            await self._progress(batch, 65, "راستی‌آزمایی نام‌های حل‌نشده با ابزارهای جستجو (agent)")
            toolbox = await self._toolbox(candidates, tanhoh, reader, catalog)
            counts = await agent_mod.run_agent(unresolved, entries, toolbox, self.emit)
            await self.emit("info", f"agent: {counts['applied']} اعمال‌شده (نیازمند تأیید) · {counts['suggested']} پیشنهاد · {counts['none']} بدون نتیجه")
            await self._check_cancel(batch)
        matching.apply_display_names(entries, grounding.display_by_code())

        await self._progress(batch, 78, "پیشنهاد پروژه از سابقه و نوع هزینه")
        await matching.suggest_projects_from_history(entries, reader, self.emit)
        await matching.classify_expenses(entries, catalog, await _expense_alias_map(self.session), llm_codes, reader, self.emit)

        batch.overrides = [f for f in (batch.overrides or []) if f != "header_description"]  # re-analysis rebuilds the header
        batch.warnings = [{"code": "ignored_fragments", "fragments": raw.ignored[:10]}] if raw.ignored else []
        derive_fields(batch, entries, catalog)
        await self.emit("info", f"سند: تاریخ {batch.voucher_date or '—'} · شماره فرعی {batch.sub_number or '—'} · جمع {batch.input_total}")
        await self._progress(batch, 95, "ثبت نتایج تحلیل")
        await self.session.commit()

    async def _toolbox(self, candidates, tanhoh, reader, catalog) -> agent_mod.Toolbox:
        from app.features.daily_payments.models import DpProjectCode

        centers = [(c.dl_code, c.dl_title) for c in await reader.project_centers()]
        mapped = (await self.session.execute(select(DpProjectCode).where(DpProjectCode.enabled.is_(True)))).scalars().all()
        projects = list(dict.fromkeys(centers + [(r.code, r.matched_title or r.project_name_norm) for r in mapped]))
        return agent_mod.Toolbox(
            people=[(c.dl_code, c.dl_title) for c in candidates], holders=set(tanhoh), projects=projects,
            reader=reader, moein_titles={code: m.title for code, m in catalog.items()},
        )

    @staticmethod
    def _fill_missing_dates(entries: list[DeEntry], today_year: int) -> None:
        """A date-less invoice inherits the nearest spoken date (previous first, else next); none at all → today."""
        known = [e for e in entries if e.entry_date]
        if not known:
            jy, jm, jd = to_jalali(date.today())
            for e in entries:
                e.entry_date = f"{jy:04d}/{jm:02d}/{jd:02d}"
                e.flags = sorted(set(e.flags or []) | {"date_defaulted"})
            return
        last: str | None = None
        for e in entries:
            if e.entry_date:
                last = e.entry_date
            elif last:
                e.entry_date = last
                e.flags = sorted(set(e.flags or []) | {"date_inherited"})
        nxt: str | None = None
        for e in reversed(entries):
            if e.entry_date and "date_inherited" not in (e.flags or []):
                nxt = e.entry_date
            elif not e.entry_date and nxt:
                e.entry_date = nxt
                e.flags = sorted(set(e.flags or []) | {"date_inherited"})

    # ---------------------------------------------------------------- run

    async def _run_voucher(self, batch: DeBatch) -> None:
        settings = get_settings()
        entries = await _load_entries(self.session, batch.id)
        problems = _run_blockers(entries)
        if problems:
            raise BadRequestError("; ".join(problems[:10]))
        catalog = await _catalog_map(self.session)
        batch.rahkaran_last_date = await ExpenseReader().last_voucher_date() or batch.rahkaran_last_date  # newest at booking time
        derive_fields(batch, entries, catalog)  # the user may have edited invoices since the analysis
        if not batch.voucher_date or not batch.header_description:
            raise BadRequestError("تاریخ یا شرح سند مشخص نیست")
        await self.emit("info", f"ساخت سند برای {len(entries)} فاکتور (یک سند، تاریخ {batch.voucher_date})")
        await self.session.execute(delete(DeVoucherLine).where(DeVoucherLine.batch_id == batch.id))
        await self.session.commit()

        credit_codes = list(settings.dp_moein_credit_codes)
        prepayment_moein = settings.dp_default_unmatched_moein
        reader = ExpenseReader()
        persons = sorted({e.level4_code for e in entries if e.level4_code})
        await self._progress(batch, 15, f"خواندن مانده‌ی {len(persons)} شخص از راهکاران")
        tanhoh = await reader.tanhoh_codes()
        balances = await reader.balances_many(persons, [prepayment_moein, *credit_codes]) if persons else {}
        last_codes = await reader.last_payable_codes(persons, credit_codes) if persons else {}
        ledgers: dict[str, PersonLedger] = {}
        for code in persons:
            nets = {sl: b.net for sl, b in balances.get(code, {}).items()}
            ledgers[code] = PersonLedger(nets=nets, last_credit_code=last_codes.get(code))
            observed = ", ".join(f"{sl}={net}" for sl, net in nets.items()) or "بدون مانده"
            await self.emit("info", f"مانده‌های «{code}»: {observed}" + (" · تنخواه‌دار" if code in tanhoh else ""))
        await self._check_cancel(batch)

        await self._progress(batch, 50, "تعیین معین‌ها و ساخت اقلام")
        inputs: list[EntryInput] = []
        for e in entries:
            moein = catalog[e.expense_moein or ""]
            desc = e.description or line_description(_desc_entry(e, catalog))
            inputs.append(
                EntryInput(
                    entry_no=e.entry_no, amount=e.amount or Decimal("0"), expense_moein=e.expense_moein,
                    l5_kind=moein.l5_kind, project_code=e.project_code, payee_code=e.level4_code, vendor_code=e.vendor_code,
                    payee_key=e.level4_code or e.payee_norm, is_tanhoh=(e.level4_code in tanhoh) if e.level4_code else False,
                    description=desc, flags=[f for f in (e.flags or []) if f in ("fuzzy_match", "llm_match", "evidence_match", "vendor_fuzzy_match", "vendor_evidence_match", "vendor_unmatched")
                                             or str(f).startswith("project_")],
                )
            )
        lines = decide_voucher(
            inputs, ledgers, batch.header_description, prepayment_moein=prepayment_moein,
            tanhoh_moein=settings.dp_tanhoh_moein, credit_codes=credit_codes,
            default_credit_moein=settings.de_default_credit_moein,
        )
        entry_ids = {e.entry_no: e.id for e in entries}
        rows = [
            DeVoucherLine(
                batch_id=batch.id, entry_id=entry_ids.get(line.entry_no) if line.entry_no else None, line_no=i,
                side=line.side, moein_code=line.moein_code, level4_code=line.level4_code, level5_code=line.level5_code,
                debit=line.debit, credit=line.credit, description=line.description, flags=line.flags, decision_trace=line.trace,
            )
            for i, line in enumerate(lines, start=1)
        ]
        self.session.add_all(rows)
        for line, i in zip(lines, range(1, len(lines) + 1)):
            await self.emit(
                "info",
                f"قلم {i}: {'بدهکار' if line.side == 'debit' else 'بستانکار'} معین {line.moein_code} "
                f"سطح۴ {line.level4_code or '—'} سطح۵ {line.level5_code or '—'} مبلغ {line.amount} ({line.trace.get('rule')})"
                + (f" پرچم‌ها: {', '.join(line.flags)}" if line.flags else ""),
                {"line_no": i, "rule": line.trace.get("rule")},
            )
        debit_total = sum((l.debit for l in lines), Decimal("0"))
        credit_total = sum((l.credit for l in lines), Decimal("0"))
        batch.last_run = {
            "line_count": len(lines), "debit_total": str(debit_total), "credit_total": str(credit_total),
            "balanced": is_balanced(lines) and debit_total == batch.input_total,
        }
        await self.session.commit()


# ------------------------------------------------------------------- export

async def export_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> tuple[bytes, schemas.ExportCheck, str]:
    from .export import ExpenseExportLine, build_voucher_xlsx

    batch = await _get_owned_batch(db, batch_id, context)
    lines = (
        await db.execute(select(DeVoucherLine).where(DeVoucherLine.batch_id == batch.id).order_by(DeVoucherLine.line_no))
    ).scalars().all()
    if not lines or not batch.voucher_date:
        raise BadRequestError("Batch has no voucher lines; run it first")
    export_lines = [
        ExpenseExportLine(
            voucher_date=batch.voucher_date, sub_number=batch.sub_number, header=batch.header_description or "",
            line_no=l.line_no, moein_code=l.moein_code, level4_code=l.level4_code, level5_code=l.level5_code,
            debit=l.debit, credit=l.credit, description=l.description,
        )
        for l in lines
    ]
    payload = await asyncio.to_thread(build_voucher_xlsx, export_lines)
    debit_total = sum((l.debit for l in lines), Decimal("0"))
    credit_total = sum((l.credit for l in lines), Decimal("0"))
    check = schemas.ExportCheck(
        line_count=len(lines), debit_total=debit_total, credit_total=credit_total,
        balanced=debit_total == credit_total == batch.input_total,
    )
    return payload, check, batch.voucher_date.replace("/", "-")
