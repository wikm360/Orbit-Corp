"""`/data-lab` API. Reading needs `data_lab.view` or `data_lab.analyst`; anything that changes data needs
`data_lab.analyst`. Mounted only when `DATA_LAB_ENABLED` is true."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.capabilities import DATA_LAB_ANALYST, DATA_LAB_VIEW
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context
from app.core.exceptions import BadRequestError, ForbiddenError
from app.features.data_lab import service

router = APIRouter(prefix="/data-lab", tags=["data-lab"])

_MAX_FILES = 50


async def require_reader(context: UserContext = Depends(get_current_user_context)) -> UserContext:
    if not (context.has_capability(DATA_LAB_VIEW) or context.has_capability(DATA_LAB_ANALYST)):
        raise ForbiddenError("You do not have access to the data lab")
    return context


async def require_analyst(context: UserContext = Depends(get_current_user_context)) -> UserContext:
    if not context.has_capability(DATA_LAB_ANALYST):
        raise ForbiddenError("Only a data-lab analyst can change the lab's data")
    return context


def _period(start: date | None, end: date | None) -> tuple[date, date] | None:
    if start is None and end is None:
        return None
    if start is None or end is None or end < start:
        raise BadRequestError("Give both ends of the period, in order")
    return start, end


class FileUpdate(BaseModel):
    company: str | None = Field(default=None, min_length=2, max_length=255)
    period_start: date | None = None
    period_end: date | None = None


@router.get("/status")
async def status(context: UserContext = Depends(require_reader)):
    """Also the frontend's "is the lab on for me" probe: 404 when off, 403 without access."""
    return {"enabled": True, "can_analyze": context.has_capability(DATA_LAB_ANALYST)}


@router.get("/companies")
async def companies(_: UserContext = Depends(require_reader), db: AsyncSession = Depends(get_db)):
    return await service.companies(db)


@router.get("/coverage")
async def coverage(_: UserContext = Depends(require_reader), db: AsyncSession = Depends(get_db)):
    return await service.coverage_summary(db)


@router.get("/files")
async def list_files(
    company_id: uuid.UUID | None = None,
    status: str | None = Query(default=None, pattern="^(queued|processing|ready|failed)$"),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    _: UserContext = Depends(require_reader),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_files(db, company_id=company_id, status=status, query=q, limit=limit, offset=offset)


@router.post("/files", status_code=201)
async def upload_files(
    files: list[UploadFile] = File(...),
    company: str | None = Form(default=None, max_length=255),
    period_start: date | None = Form(default=None),
    period_end: date | None = Form(default=None),
    context: UserContext = Depends(require_analyst),
    db: AsyncSession = Depends(get_db),
):
    """Uploads into the lab only (no volume report involved). Company and period are detected when not given."""
    if len(files) > _MAX_FILES:
        raise BadRequestError(f"At most {_MAX_FILES} files at once")
    period = _period(period_start, period_end)
    company_id = (await service.get_or_create_company(db, company.strip())).id if company and company.strip() else None
    limit = get_settings().max_upload_size_mb * 1024 * 1024
    results, queued = [], []
    for upload in files:
        name = upload.filename or "file"
        try:
            data = await upload.read(limit + 1)
            file, created = await service.register_file(
                db, filename=name, data=data, source="upload", uploaded_by=context.id, company_id=company_id, period=period,
            )
        except BadRequestError as error:
            results.append({"filename": name, "status": "rejected", "error": error.detail, "id": None})
            continue
        results.append({"filename": name, "status": "accepted" if created else "duplicate", "error": None, "id": file.id})
        if created:
            queued.append(file.id)
    await db.commit()
    service.enqueue_files(queued)
    return {"items": results}


@router.post("/files/import-volume-reports")
async def import_volume_reports(context: UserContext = Depends(require_analyst), db: AsyncSession = Depends(get_db)):
    """Backfill: every file already attached to a volume report. Safe to repeat (same bytes are stored once)."""
    result = await service.import_report_files(db, user_id=context.id)
    service.enqueue_files(result["queued"])
    return {"queued": len(result["queued"]), "existing": result["existing"], "skipped": result["skipped"]}


@router.get("/files/{file_id}")
async def file_detail(file_id: uuid.UUID, _: UserContext = Depends(require_reader), db: AsyncSession = Depends(get_db)):
    return await service.file_detail(db, await service.get_file(db, file_id))


@router.patch("/files/{file_id}")
async def update_file(file_id: uuid.UUID, payload: FileUpdate, _: UserContext = Depends(require_analyst), db: AsyncSession = Depends(get_db)):
    file = await service.get_file(db, file_id)
    await service.update_file(db, file, company_name=payload.company, period=_period(payload.period_start, payload.period_end))
    return await service.file_detail(db, file)


@router.post("/files/{file_id}/reprocess", status_code=202)
async def reprocess(file_id: uuid.UUID, _: UserContext = Depends(require_analyst), db: AsyncSession = Depends(get_db)):
    file = await service.reprocess(db, await service.get_file(db, file_id))
    return {"id": file.id, "status": file.status}


@router.delete("/files/{file_id}", status_code=204)
async def delete_file(file_id: uuid.UUID, _: UserContext = Depends(require_analyst), db: AsyncSession = Depends(get_db)):
    await service.delete_file(db, await service.get_file(db, file_id))


@router.get("/sheets/{sheet_id}/source")
async def sheet_source(sheet_id: uuid.UUID, _: UserContext = Depends(require_reader), db: AsyncSession = Depends(get_db)):
    return await service.sheet_source(db, sheet_id)


@router.get("/sheets/{sheet_id}/records")
async def sheet_records(sheet_id: uuid.UUID, _: UserContext = Depends(require_reader), db: AsyncSession = Depends(get_db)):
    return await service.sheet_records(db, sheet_id)
