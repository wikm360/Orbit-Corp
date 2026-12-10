"""Daily-payments HTTP API. Thin handlers: dependency + service call.

Every route needs `can_use_daily_payments` (router dependency AND a re-check in the service) — an independent
delegated permission, NOT accounting access; the router is only registered at all when
`DAILY_PAYMENTS_ENABLED=true` (see `app/main.py`).
"""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context, require_daily_payments_access

from . import service, schemas

router = APIRouter(
    prefix="/daily-payments",
    tags=["daily-payments"],
    dependencies=[Depends(require_daily_payments_access)],
)

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _content_disposition(filename: str) -> str:
    # Persian-ish filenames must be RFC 5987 encoded; ASCII fallback keeps old clients happy.
    return f"attachment; filename*=UTF-8''{quote(filename)}"


# NOTE: /settings/* routes are declared before /{batch_id} so "settings" is never parsed as a batch UUID.


@router.get("/settings/project-codes", response_model=list[schemas.ProjectCodeRead])
async def list_project_codes(db: AsyncSession = Depends(get_db)):
    return await service.list_project_codes(db)


@router.post("/settings/project-codes", response_model=schemas.ProjectCodeRead, status_code=201)
async def create_project_code(
    payload: schemas.ProjectCodeCreate,
    db: AsyncSession = Depends(get_db),
):
    return await service.create_project_code(db, payload)


@router.put("/settings/project-codes/{code_id}", response_model=schemas.ProjectCodeRead)
async def update_project_code(
    code_id: uuid.UUID,
    payload: schemas.ProjectCodeUpdate,
    db: AsyncSession = Depends(get_db),
):
    return await service.update_project_code(db, code_id, payload)


@router.post("", response_model=schemas.BatchDetail, status_code=201)
async def create_batch(
    file: UploadFile = File(...),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Upload a daily-payments sheet: creates the batch, parses and stores its rows (draft)."""
    data = await file.read()
    return await service.create_batch(db, data, file.filename or "upload.xlsx", context)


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
    batch_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Rows, voucher lines, flags and decision traces of one batch (creator or admin)."""
    return await service.get_batch(db, batch_id, context)


@router.post("/{batch_id}/preview", response_model=schemas.JobState, status_code=202)
async def start_preview_job(
    batch_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Starts the matching job in the background; poll `GET /{id}/job` for progress, the step log and cancellation."""
    return await service.start_preview_job(db, batch_id, context)


@router.get("/{batch_id}/job", response_model=schemas.JobState)
async def get_job_state(
    batch_id: uuid.UUID,
    after_seq: int = Query(0, ge=0),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Progress bar + the detailed step log written as the job runs (survives page refreshes)."""
    return await service.job_state(db, batch_id, context, after_seq=after_seq)


@router.post("/{batch_id}/cancel", response_model=schemas.JobState)
async def cancel_job(
    batch_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Cooperative cancellation: the running job stops between steps and marks itself cancelled."""
    return await service.cancel_job(db, batch_id, context)


@router.put("/{batch_id}/rows/{row_id}", response_model=schemas.RowRead)
async def update_row(
    batch_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: schemas.RowUpdate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Manual preview fixes: level-4 code, sheba/description edits, accepting the LLM suggestion, confirming a match."""
    return await service.update_row(db, batch_id, row_id, payload, context)


@router.post("/{batch_id}/aliases", response_model=schemas.AliasRead, status_code=201)
async def save_alias(
    batch_id: uuid.UUID,
    payload: schemas.AliasCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Store a confirmed alias in the person-matching memory (first rung of the ladder for future uploads)."""
    return await service.save_alias(db, batch_id, payload, context)


@router.post("/{batch_id}/run", response_model=schemas.JobState, status_code=202)
async def start_run_job(
    batch_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Starts the voucher build in the background (Rahkaran balances + sheba, decision engine, lines 1..n)."""
    return await service.start_run_job(db, batch_id, context)


@router.get("/{batch_id}/export")
async def export_batch(
    batch_id: uuid.UUID,
    format: str = Query("xlsx", pattern="^xlsx$"),
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    """Download the 50-column Rahkaran voucher file; control sums ride on the response headers."""
    payload, check, batch_date = await service.export_batch(db, batch_id, context)
    return Response(
        content=payload,
        media_type=_XLSX_MIME,
        headers={
            "Content-Disposition": _content_disposition(f"rahkaran-voucher-dp-{batch_date}.xlsx"),
            "X-Line-Count": str(check.line_count),
            "X-Debit-Total": str(check.debit_total),
            "X-Totals-Match": "true" if check.totals_match else "false",
        },
    )
