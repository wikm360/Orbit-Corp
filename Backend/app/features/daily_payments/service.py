"""Coordination of the daily-payments flow: upload → preview → manual fixes → run → export.

Service commits; the router stays thin. Access is `can_use_accounting` (checked again here, not only in the
router dependency) and a batch is visible to its creator and to admins only. Rahkaran calls go through
`rahkaran.RahkaranReader` (per-run cache) inside `asyncio.to_thread`; heavy Excel work is threaded too.
Sheba/person names never reach the logs and the LLM only ever proposes names or extracts a sheba string.
"""

import asyncio
import hashlib
import uuid
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.text_normalization import norm_key

from . import parser, rahkaran, schemas, seed_data
from .decision import DecisionInput, decide
from .models import BatchStatus, DpBatch, DpPersonAlias, DpProjectCode, DpRow, DpVoucherLine

WARNING_DUPLICATE = "duplicate_upload"
WARNING_TOTAL_MISMATCH = "total_mismatch"
FLAG_FUZZY = "fuzzy_match"
FLAG_LLM = "llm_match"


def _check_access(context: UserContext) -> None:
    # Second gate besides the router dependency: revocation must apply mid-request too.
    if not context.can_use_accounting:
        raise ForbiddenError("Accounting access is required for this action")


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


def _row_read(row: DpRow, project_codes: dict[str, str]) -> schemas.RowRead:
    data = schemas.RowRead.model_validate(row)
    data.project_code = project_codes.get(row.project_name_norm)
    return data


async def _project_code_map(db: AsyncSession) -> dict[str, str]:
    rows = (await db.execute(select(DpProjectCode).where(DpProjectCode.enabled.is_(True)))).scalars().all()
    return {r.project_name_norm: r.code for r in rows}


async def _alias_map(db: AsyncSession) -> dict[str, rahkaran.DlCandidate]:
    rows = (await db.execute(select(DpPersonAlias))).scalars().all()
    return {r.alias_norm: rahkaran.DlCandidate(r.level4_code, r.person_name) for r in rows}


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
        DpProjectCode(project_name_norm=name_norm, code=code)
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


# ------------------------------------------------------------------- preview + manual fixes

async def preview_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.PreviewResponse:
    """Matching ladder (R11) + project-code resolution; stores the outcome on the rows, never voucher lines."""
    batch = await _get_owned_batch(db, batch_id, context, with_rows=True)
    if not batch.rows:
        raise BadRequestError("Batch has no rows")
    settings = get_settings()

    aliases = await _alias_map(db)
    project_codes = await _project_code_map(db)
    reader = rahkaran.RahkaranReader()
    candidates = await reader.candidates()

    for row in batch.rows:
        if row.match_source in ("manual", "llm"):
            # Manual fixes and accepted LLM suggestions survive a re-preview.
            continue
        outcome = rahkaran.match_person(row.raw_name, row.name_norm, candidates, aliases)
        row.level4_code = outcome.level4_code
        row.matched_name = outcome.matched_name
        row.match_source = outcome.source
        row.confirmed = outcome.source in ("alias", "exact")
        row.suggested_level4_code = None
        row.suggested_name = None
        flags: list[str] = []
        if outcome.fuzzy:
            flags.append(FLAG_FUZZY)
        if not outcome.level4_code and settings.dp_llm_assist_enabled:
            shortlist = rahkaran.fuzzy_candidates(row.name_norm, candidates)
            suggestion = await rahkaran.llm_suggest_person(row.raw_name, row.name_norm, shortlist)
            if suggestion:
                row.suggested_level4_code, row.suggested_name = suggestion
                flags.append(FLAG_LLM)
        if outcome.level4_code is None:
            flags.append("person_unmatched")
        if row.project_name_norm not in project_codes:
            flags.append("project_no_code")
        row.flags = flags
    await db.commit()

    return schemas.PreviewResponse(
        batch_id=batch.id,
        status=batch.status.value,
        rows=[_row_read(row, project_codes) for row in sorted(batch.rows, key=lambda r: r.row_no)],
    )


async def update_row(
    db: AsyncSession, batch_id: uuid.UUID, row_id: uuid.UUID, payload: schemas.RowUpdate, context: UserContext
) -> schemas.RowRead:
    batch = await _get_owned_batch(db, batch_id, context)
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


# ------------------------------------------------------------------- run (Rahkaran + decision)

async def run_batch(db: AsyncSession, batch_id: uuid.UUID, context: UserContext) -> schemas.RunResult:
    """Final pass: balances + sheba from Rahkaran, decision engine, voucher lines 1..n (single document, R2)."""
    batch = await _get_owned_batch(db, batch_id, context, with_rows=True)
    if not batch.rows:
        raise BadRequestError("Batch has no rows")
    if batch.status == BatchStatus.PROCESSING:
        raise ConflictError("Batch is already running")
    settings = get_settings()
    credit_codes = list(settings.dp_moein_credit_codes)
    default_moein = settings.dp_default_unmatched_moein
    target_codes = credit_codes + [default_moein]

    batch.status = BatchStatus.PROCESSING
    await db.execute(delete(DpVoucherLine).where(DpVoucherLine.batch_id == batch.id))
    await db.commit()

    try:
        project_codes = await _project_code_map(db)
        reader = rahkaran.RahkaranReader()
        lines: list[DpVoucherLine] = []
        for line_no, row in enumerate(sorted(batch.rows, key=lambda r: r.row_no), start=1):
            # Match flags carry over; person_unmatched / project_no_code are recomputed by the decision engine.
            row_flags = [f for f in (row.flags or []) if f in (FLAG_FUZZY, FLAG_LLM)]
            sheba = row.sheba  # manual entry wins (R10: preview-editable)
            balances: dict[str, Decimal] = {}
            if row.level4_code:
                stored = await reader.balances(row.level4_code, target_codes)
                balances = {code: b.net for code, b in stored.items()}
                if sheba is None:
                    descriptions = await reader.recent_descriptions(row.level4_code)
                    sheba = rahkaran.extract_sheba_regex(descriptions)
                    if sheba is None and settings.dp_llm_assist_enabled:
                        sheba = await rahkaran.extract_sheba_llm(descriptions)
                    if sheba is None:
                        row_flags.append("sheba_missing")
            decision = decide(
                DecisionInput(
                    level4_code=row.level4_code,
                    balances=balances,
                    project_code=project_codes.get(row.project_name_norm),
                ),
                credit_codes,
                default_moein,
            )
            description = row.description or (
                f"پرداخت به حساب ({row.matched_name or row.raw_name}) "
                f"به شماره شبا ({sheba or ''}) بابت پروژه ({row.project_name})"
            )
            flags = sorted(set(row_flags) | set(decision.flags))
            trace = dict(decision.trace)
            trace["match_source"] = row.match_source
            lines.append(
                DpVoucherLine(
                    batch_id=batch.id,
                    row_id=row.id,
                    line_no=line_no,
                    moein_code=decision.moein_code,
                    level4_code=decision.level4_code,
                    level5_code=decision.level5_code,
                    debit=row.amount,
                    description=description,
                    sheba=sheba,
                    flags=flags,
                    decision_trace=trace,
                )
            )
        db.add_all(lines)
        batch.status = BatchStatus.READY
        await db.commit()
    except Exception:
        # The batch stays inspectable; a re-run replaces status and lines.
        batch.status = BatchStatus.FAILED
        await db.commit()
        raise

    debit_total = sum((line.debit for line in lines), Decimal("0"))
    return schemas.RunResult(
        batch_id=batch.id,
        status=batch.status.value,
        line_count=len(lines),
        debit_total=debit_total,
        totals_match=debit_total == batch.input_total,
    )


# ------------------------------------------------------------------- export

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
