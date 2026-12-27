"""Files in the lab: storing, importing from volume reports, and the read models behind the API."""

import asyncio
import hashlib
import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.features.data_lab import queue
from app.features.data_lab.extraction.grid import SUPPORTED
from app.features.data_lab.models import (
    FACT_MODELS, LabBlock, LabCompany, LabFile, LabProject, LabSheet,
)
from app.features.data_lab.pipeline import get_or_create_company

logger = logging.getLogger(__name__)


def _store(content_hash: str, suffix: str, data: bytes) -> str:
    """The lab keeps its own copy, so deleting a document or report never breaks the lineage of stored facts."""
    directory = Path(get_settings().upload_dir) / "data_lab"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{content_hash}{suffix}"
    if not path.exists():
        partial = path.with_suffix(f"{suffix}.{uuid.uuid4().hex}.part")
        partial.write_bytes(data)
        partial.replace(path)
    return str(path)


async def register_file(
    db: AsyncSession, *, filename: str, data: bytes, source: str, uploaded_by: uuid.UUID | None,
    company_id: uuid.UUID | None = None, period: tuple[date, date] | None = None, fallback: tuple[date, date] | None = None,
    vr_report_file_id: uuid.UUID | None = None,
) -> tuple[LabFile, bool]:
    """Returns (file, created). The same bytes are stored once; re-registering only fills in missing facts."""
    filename = Path(filename).name[:500]
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise BadRequestError(f"Unsupported file type '{suffix}'. Supported: {', '.join(SUPPORTED)}")
    if not data:
        raise BadRequestError("The file is empty")
    if len(data) > get_settings().max_upload_size_mb * 1024 * 1024:
        raise BadRequestError("The file is too large")
    content_hash = hashlib.sha256(data).hexdigest()
    existing = (await db.execute(select(LabFile).where(LabFile.content_hash == content_hash))).scalar_one_or_none()
    if existing is not None:
        return existing, False
    stored = await asyncio.to_thread(_store, content_hash, suffix, data)
    file = LabFile(
        filename=filename, stored_path=stored, content_hash=content_hash, size_bytes=len(data), source=source,
        uploaded_by=uploaded_by, vr_report_file_id=vr_report_file_id, company_id=company_id,
        company_locked=company_id is not None,
        period_start=period[0] if period else None, period_end=period[1] if period else None,
        period_locked=period is not None,
        fallback_start=fallback[0] if fallback else None, fallback_end=fallback[1] if fallback else None,
    )
    db.add(file)
    await db.commit()
    return file, True


async def import_report_files(db: AsyncSession, *, report_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None) -> dict:
    """Copies the files of one volume report (or of all of them) into the lab. Returns the ids still to be processed."""
    from app.features.documents.models import Document
    from app.features.volume_report.models import Company, Report, ReportFile
    from app.features.volume_report.service import resolve_document_path

    query = (select(ReportFile, Report, Document, Company)
             .join(Report, Report.id == ReportFile.report_id)
             .join(Document, Document.id == ReportFile.document_id)
             .outerjoin(Company, Company.id == ReportFile.company_id)
             .order_by(Report.period_start, ReportFile.created_at))
    if report_id is not None:
        query = query.where(ReportFile.report_id == report_id)
    queued: list[uuid.UUID] = []
    existing = skipped = 0
    for report_file, report, document, company in (await db.execute(query)).all():
        try:
            path = Path(resolve_document_path(document))
            data = await asyncio.to_thread(path.read_bytes)
            lab_company = (await get_or_create_company(db, company.name)).id if company else None
            file, created = await register_file(
                db, filename=report_file.filename, data=data, source="volume_report", uploaded_by=user_id or document.uploaded_by,
                company_id=lab_company, fallback=(report.period_start, report.period_end), vr_report_file_id=report_file.id,
            )
        except Exception as error:  # one unreadable document must not stop the backfill
            logger.warning("Data lab could not import report file %s: %s", report_file.id, error)
            await db.rollback()
            skipped += 1
            continue
        if created or file.status == "failed":
            queued.append(file.id)
        else:
            existing += 1
    await db.commit()
    return {"queued": queued, "existing": existing, "skipped": skipped}


def enqueue_files(file_ids: list[uuid.UUID]) -> None:
    for file_id in file_ids:
        queue.enqueue_file(file_id)


async def get_file(db: AsyncSession, file_id: uuid.UUID) -> LabFile:
    file = await db.get(LabFile, file_id)
    if file is None:
        raise NotFoundError("File not found")
    return file


async def get_sheet(db: AsyncSession, sheet_id: uuid.UUID, *, with_grid: bool = False) -> LabSheet:
    query = select(LabSheet).where(LabSheet.id == sheet_id)
    if with_grid:
        query = query.options(undefer(LabSheet.grid))
    sheet = (await db.execute(query)).scalar_one_or_none()
    if sheet is None:
        raise NotFoundError("Sheet not found")
    return sheet


async def delete_file(db: AsyncSession, file: LabFile) -> None:
    path = Path(file.stored_path)
    await db.execute(delete(LabFile).where(LabFile.id == file.id))
    await db.commit()
    # Projects and companies that only existed through this file would linger as empty entries.
    await db.execute(delete(LabProject).where(~select(LabSheet.id).where(LabSheet.project_id == LabProject.id).exists()))
    await db.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not remove stored data-lab file %s", path)


async def reprocess(db: AsyncSession, file: LabFile) -> LabFile:
    file.status, file.error = "queued", None
    await db.commit()
    queue.enqueue_file(file.id)
    return file


async def update_file(db: AsyncSession, file: LabFile, *, company_name: str | None, period: tuple[date, date] | None) -> LabFile:
    """Manual correction of the detected company/period; applied to the facts without re-reading the file."""
    values: dict = {}
    if company_name is not None:
        company = await get_or_create_company(db, company_name.strip())
        file.company_id, file.company_locked = company.id, True
        values["company_id"] = company.id
    if period is not None:
        file.period_start, file.period_end = period
        file.period_locked = True
        values["period_start"], values["period_end"] = period
    await db.commit()
    if values:
        await reprocess(db, file)  # project identities depend on the company
    return file


_WEEKLY_MAX_DAYS = 10


def week_of(start: date | None, end: date | None) -> date | None:
    """Files of one reporting week print slightly different dates (2nd–8th vs 2nd–9th). The Monday of the period's middle
    day groups them; longer periods (monthly plans) keep their own start."""
    if start is None or end is None:
        return None
    if (end - start).days > _WEEKLY_MAX_DAYS:
        return start
    middle = start + (end - start) / 2
    return middle - timedelta(days=middle.weekday())


def _file_row(file: LabFile, company: str | None) -> dict:
    return {
        "id": file.id, "filename": file.filename, "source": file.source, "company_id": file.company_id, "company": company,
        "period_start": file.period_start, "period_end": file.period_end, "week": week_of(file.period_start, file.period_end),
        "basis": file.basis, "status": file.status,
        "error": file.error, "size_bytes": file.size_bytes, "stats": file.stats or {},
        "extractor_version": file.extractor_version, "created_at": file.created_at, "processed_at": file.processed_at,
    }


async def list_files(
    db: AsyncSession, *, company_id: uuid.UUID | None = None, status: str | None = None, query: str | None = None,
    limit: int = 500, offset: int = 0,
) -> dict:
    conditions = []
    if company_id:
        conditions.append(LabFile.company_id == company_id)
    if status:
        conditions.append(LabFile.status == status)
    if query:
        conditions.append(LabFile.filename.ilike(f"%{query.replace('%', '').replace('_', ' ').strip()}%"))
    total = await db.scalar(select(func.count()).select_from(LabFile).where(*conditions))
    rows = await db.execute(
        select(LabFile, LabCompany.name).outerjoin(LabCompany, LabCompany.id == LabFile.company_id).where(*conditions)
        .order_by(LabFile.period_start.desc().nulls_last(), LabFile.created_at.desc(), LabFile.id).limit(limit).offset(offset)
    )
    return {"total": total or 0, "items": [_file_row(f, name) for f, name in rows.all()]}


async def file_detail(db: AsyncSession, file: LabFile) -> dict:
    company = await db.get(LabCompany, file.company_id) if file.company_id else None
    rows = await db.execute(
        select(LabSheet, LabProject.name).outerjoin(LabProject, LabProject.id == LabSheet.project_id)
        .where(LabSheet.file_id == file.id).order_by(LabSheet.sheet_index)
    )
    sheets = rows.all()
    blocks = await db.execute(
        select(LabBlock.sheet_id, LabBlock.status, LabBlock.check_status, func.count())
        .join(LabSheet, LabSheet.id == LabBlock.sheet_id).where(LabSheet.file_id == file.id)
        .group_by(LabBlock.sheet_id, LabBlock.status, LabBlock.check_status)
    )
    counts: dict[uuid.UUID, dict[str, int]] = {}
    for sheet_id, status, check, number in blocks.all():
        entry = counts.setdefault(sheet_id, {})
        entry[status] = entry.get(status, 0) + number
        if check == "mismatch":
            entry["mismatch"] = entry.get("mismatch", 0) + number
    return {
        **_file_row(file, company.name if company else None),
        "sheets": [_sheet_row(sheet, project, counts.get(sheet.id, {})) for sheet, project in sheets],
    }


def _sheet_row(sheet: LabSheet, project: str | None, blocks: dict[str, int]) -> dict:
    return {
        "id": sheet.id, "index": sheet.sheet_index, "name": sheet.name, "visibility": sheet.visibility, "kind": sheet.kind,
        "status": sheet.status, "reason": sheet.reason, "project": project, "basis": sheet.basis, "source": sheet.source,
        "n_rows": sheet.n_rows, "n_cols": sheet.n_cols, "truncated": sheet.truncated, "coverage": sheet.coverage,
        "reconciliation": sheet.reconciliation, "meta": sheet.meta, "warnings": sheet.warnings, "block_counts": blocks,
    }


def _plain(value):
    """Money leaves the API as exact decimal strings, never as binary floats."""
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    return value


def _block_row(block: LabBlock) -> dict:
    return {
        "id": block.id, "kind": block.kind, "status": block.status, "r0": block.r0, "c0": block.c0, "r1": block.r1,
        "c1": block.c1, "fingerprint": block.fingerprint, "note": block.note, "check": block.check_status,
        "declared_total": _plain(block.declared_total), "computed_total": _plain(block.computed_total),
    }


async def sheet_source(db: AsyncSession, sheet_id: uuid.UUID) -> dict:
    """«دیدن منبع»: the cells as read, with the blocks drawn on them."""
    sheet = await get_sheet(db, sheet_id, with_grid=True)
    file = await db.get(LabFile, sheet.file_id)
    project = await db.get(LabProject, sheet.project_id) if sheet.project_id else None
    blocks = (await db.execute(select(LabBlock).where(LabBlock.sheet_id == sheet.id).order_by(LabBlock.r0, LabBlock.c0))).scalars()
    block_rows = [_block_row(b) for b in blocks]
    counts: dict[str, int] = {}
    for block in block_rows:
        counts[block["status"]] = counts.get(block["status"], 0) + 1
    return {
        **_sheet_row(sheet, project.name if project else None, counts),
        "file_id": file.id, "filename": file.filename, "grid": sheet.grid, "hidden_rows": sheet.hidden_rows, "blocks": block_rows,
    }


_LINEAGE = ("id", "row_no", "col_from", "col_to", "basis", "block_id", "flags")
_DIMENSIONS = {"id", "file_id", "sheet_id", "block_id", "company_id", "project_id", "basis", "period_start", "period_end",
               "row_no", "col_from", "col_to", "flags"}


async def sheet_records(db: AsyncSession, sheet_id: uuid.UUID) -> dict:
    await get_sheet(db, sheet_id)
    datasets: dict[str, list[dict]] = {}
    for dataset, model in FACT_MODELS.items():
        rows = (await db.execute(select(model).where(model.sheet_id == sheet_id).order_by(model.row_no, model.col_from))).scalars().all()
        if not rows:
            continue
        columns = [c.key for c in model.__table__.columns if c.key not in _DIMENSIONS]
        datasets[dataset] = [{**{k: getattr(r, k) for k in _LINEAGE}, **{k: _plain(getattr(r, k)) for k in columns}} for r in rows]
    return {"sheet_id": sheet_id, "datasets": datasets}


async def coverage_summary(db: AsyncSession) -> dict:
    """One row per company and period: what was read, what was not. Plus the sheets that need a person."""
    rows = await db.execute(
        select(LabFile, LabCompany.name).outerjoin(LabCompany, LabCompany.id == LabFile.company_id)
        .order_by(LabFile.period_start.desc().nulls_last())
    )
    groups: dict[tuple, dict] = {}
    for file, company in rows.all():
        week = week_of(file.period_start, file.period_end)
        group = groups.setdefault((week, company), {
            "week": week, "period_start": file.period_start, "period_end": file.period_end, "company": company,
            "company_id": file.company_id, "files": 0, "failed_files": 0,
            "sheets": 0, "cells": 0, "extracted": 0, "ignored": 0, "unknown": 0, "reconciled": 0, "mismatch": 0, "no_total": 0,
            "explained": 0,
        })
        stats = file.stats or {}
        if file.period_start:
            group["period_start"] = min(group["period_start"], file.period_start)
            group["period_end"] = max(group["period_end"], file.period_end)
        group["files"] += 1
        group["failed_files"] += file.status == "failed"
        group["sheets"] += stats.get("sheets", 0)
        for name in ("cells", "extracted", "ignored", "unknown"):
            group[name] += stats.get("cells", {}).get(name, 0)
        for name in ("reconciled", "mismatch", "no_total", "explained"):
            group[name] += stats.get("expense_checks", {}).get(name, 0)

    problems = await db.execute(
        select(LabSheet, LabFile.filename, LabFile.period_start, LabCompany.name, LabProject.name)
        .join(LabFile, LabFile.id == LabSheet.file_id)
        .outerjoin(LabCompany, LabCompany.id == LabFile.company_id)
        .outerjoin(LabProject, LabProject.id == LabSheet.project_id)
        .where(or_(LabSheet.status.in_(("failed", "unknown")),
                   LabSheet.reconciliation["status"].astext.in_(("mismatch", "explained", "no_total"))
                   & (LabSheet.kind == "expense") & (LabSheet.status == "extracted")))
        .order_by(LabFile.period_start.desc().nulls_last(), LabFile.filename, LabSheet.sheet_index).limit(500)
    )
    return {
        "periods": list(groups.values()),
        "problems": [{
            "sheet_id": s.id, "file_id": s.file_id, "filename": filename, "sheet": s.name, "period_start": period,
            "company": company, "project": project, "kind": s.kind, "status": s.status,
            "check": (s.reconciliation or {}).get("status") if s.kind == "expense" else None,
            "reason": (s.reconciliation or {}).get("reason") if s.status == "extracted" else s.reason,
        } for s, filename, period, company, project in problems.all()],
    }


async def companies(db: AsyncSession) -> list[dict]:
    rows = await db.execute(select(LabCompany).order_by(LabCompany.name))
    return [{"id": c.id, "name": c.name} for c in rows.scalars()]
