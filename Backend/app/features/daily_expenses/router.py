"""Daily-expenses HTTP API. Thin handlers: dependency + service call.

Same gate as daily payments: `require_daily_payments_access` on every route (and re-checked in the service); the router is
only registered when `DAILY_EXPENSES_ENABLED=true` (see `app/main.py`).
"""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context, require_daily_payments_access
from app.core.exceptions import BadRequestError

from . import schemas, service

router = APIRouter(
    prefix="/daily-expenses",
    tags=["daily-expenses"],
    dependencies=[Depends(require_daily_payments_access)],
)

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _content_disposition(filename: str) -> str:
    return f"attachment; filename*=UTF-8''{quote(filename)}"


# NOTE: static paths (/settings/*, /aliases) are declared before /{batch_id} so they are never parsed as a UUID.

@router.get("/settings/moeins", response_model=list[schemas.ExpenseMoeinRead])
async def list_moeins(context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)):
    """The closed catalog of expense moeins the model may choose from (+ what level 5 holds for each)."""
    return await service.list_moeins(db, context)


@router.put("/settings/moeins/{sl_code}", response_model=schemas.ExpenseMoeinRead)
async def update_moein(
    sl_code: str,
    payload: schemas.ExpenseMoeinUpdate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.update_moein(db, sl_code, payload, context)


@router.post("/aliases", response_model=schemas.AliasRead, status_code=201)
async def save_alias(
    payload: schemas.AliasCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Store a confirmed person alias (shared with daily payments: first rung of both matching ladders)."""
    return await service.save_alias(db, payload, context)


@router.post("", response_model=schemas.BatchDetail, status_code=201)
async def create_batch(
    payload: schemas.BatchCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Starts a document. `transcript` is optional — add voice clips afterwards with POST /{id}/voice."""
    return await service.create_batch(db, payload, context)


@router.get("", response_model=schemas.BatchPage)
async def list_batches(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_batches(db, context, limit=limit, offset=offset)


@router.get("/{batch_id}", response_model=schemas.BatchDetail)
async def get_batch(
    batch_id: uuid.UUID, context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)
):
    return await service.get_batch(db, batch_id, context)


@router.put("/{batch_id}", response_model=schemas.BatchDetail)
async def update_batch(
    batch_id: uuid.UUID,
    payload: schemas.BatchUpdate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Edit the transcript / default project / the derived voucher date, sub-number and header description."""
    return await service.update_batch(db, batch_id, payload, context)


@router.post("/{batch_id}/voice", response_model=schemas.VoiceResult)
async def add_voice(
    batch_id: uuid.UUID,
    file: UploadFile = File(...),
    duration_seconds: float = Form(...),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Transcribes one voice clip (16 kHz mono WAV, like chat voice messages) and appends it to the batch transcript."""
    settings = get_settings()
    wav_bytes = await file.read()
    if len(wav_bytes) > settings.voice_max_size_mb * 1024 * 1024:
        raise BadRequestError("Voice recording exceeds the maximum allowed size")
    if not 0 < duration_seconds <= settings.voice_max_duration_seconds:
        raise BadRequestError("Voice recording duration is out of the allowed range")
    return await service.append_voice(db, batch_id, wav_bytes, duration_seconds, context)


@router.post("/{batch_id}/analyze", response_model=schemas.JobState, status_code=202)
async def start_analyze_job(
    batch_id: uuid.UUID, context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)
):
    """Background job: model cleans the transcript → deterministic numbers/dates → person/project/expense matching.
    Replaces the batch's invoices; poll GET /{id}/job."""
    return await service.start_analyze_job(db, batch_id, context)


@router.post("/{batch_id}/run", response_model=schemas.JobState, status_code=202)
async def start_run_job(
    batch_id: uuid.UUID, context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)
):
    """Background job: Rahkaran balances + decision engine → the voucher lines (debit per invoice, credit per person)."""
    return await service.start_run_job(db, batch_id, context)


@router.get("/{batch_id}/job", response_model=schemas.JobState)
async def get_job_state(
    batch_id: uuid.UUID,
    after_seq: int = Query(0, ge=0),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.job_state(db, batch_id, context, after_seq=after_seq)


@router.post("/{batch_id}/cancel", response_model=schemas.JobState)
async def cancel_job(
    batch_id: uuid.UUID, context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)
):
    return await service.cancel_job(db, batch_id, context)


@router.put("/{batch_id}/entries/{entry_id}", response_model=schemas.EntryRead)
async def update_entry(
    batch_id: uuid.UUID,
    entry_id: uuid.UUID,
    payload: schemas.EntryUpdate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Manual fixes of one invoice: amount/date/payee/category, person code, expense moein, project, accepting suggestions."""
    return await service.update_entry(db, batch_id, entry_id, payload, context)


@router.delete("/{batch_id}/entries/{entry_id}", status_code=204)
async def delete_entry(
    batch_id: uuid.UUID,
    entry_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    await service.delete_entry(db, batch_id, entry_id, context)
    return Response(status_code=204)


@router.get("/{batch_id}/export")
async def export_batch(
    batch_id: uuid.UUID, context: UserContext = Depends(get_current_user_context), db: AsyncSession = Depends(get_db)
):
    """Download the 50-column Rahkaran voucher file; control sums ride on the response headers."""
    payload, check, voucher_date = await service.export_batch(db, batch_id, context)
    return Response(
        content=payload,
        media_type=_XLSX_MIME,
        headers={
            "Content-Disposition": _content_disposition(f"rahkaran-voucher-de-{voucher_date}.xlsx"),
            "X-Line-Count": str(check.line_count),
            "X-Debit-Total": str(check.debit_total),
            "X-Credit-Total": str(check.credit_total),
            "X-Balanced": "true" if check.balanced else "false",
        },
    )
