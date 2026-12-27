"""Worker side of the data lab: read a stored file, run the extractors, replace its sheets/blocks/facts.

Reprocessing is idempotent: everything derived from a file is deleted and rebuilt. The volume report is only read.
"""

import asyncio
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.features.data_lab import detect
from app.features.data_lab.extraction.engine import EXTRACTOR_VERSION, extract_grids, is_planned
from app.features.data_lab.extraction.grid import read_grids
from app.features.data_lab.extraction.model import Sheet, SheetGrid, label
from app.features.data_lab.models import FACT_MODELS, LabBlock, LabCompany, LabFile, LabProject, LabSheet

logger = logging.getLogger(__name__)

_MAX_NUMBER = Decimal("1e22")  # beyond any real rial amount; glued PDF digits must not overflow NUMERIC(28,4)


async def get_or_create_company(db: AsyncSession, name: str) -> LabCompany:
    norm = label(name)[:255]
    company = (await db.execute(select(LabCompany).where(LabCompany.name_norm == norm))).scalar_one_or_none()
    if company is None:
        company = LabCompany(name=name[:255], name_norm=norm, aliases=[])
        db.add(company)
        await db.flush()
    return company


async def _get_or_create_project(db: AsyncSession, cache: dict, company_id: uuid.UUID | None, name: str) -> uuid.UUID:
    norm = label(name)[:500]
    if norm not in cache:
        query = select(LabProject).where(LabProject.name_norm == norm)
        query = query.where(LabProject.company_id == company_id) if company_id else query.where(LabProject.company_id.is_(None))
        project = (await db.execute(query.limit(1))).scalar_one_or_none()
        if project is None:
            project = LabProject(company_id=company_id, name=name[:500], name_norm=norm)
            db.add(project)
            await db.flush()
        cache[norm] = project.id
    return cache[norm]


async def _known_companies(db: AsyncSession) -> list[tuple[str, list[str]]]:
    from app.features.volume_report.models import Company

    known = [(c.name, list(c.aliases or [])) for c in (await db.execute(select(LabCompany))).scalars()]
    names = {label(name) for name, _ in known}
    for company in (await db.execute(select(Company))).scalars():
        if label(company.name) not in names:
            known.append((company.name, list(company.aliases or [])))
    return known


def _fit(model, data: dict) -> tuple[dict, list[str]]:
    """Keeps the model's own fields, within their column limits."""
    values, flags = {}, []
    columns = model.__table__.columns
    for key, value in data.items():
        if key not in columns:
            continue
        length = getattr(columns[key].type, "length", None)
        if isinstance(value, str) and length:
            value = value[:length]
        elif isinstance(value, Decimal) and (not value.is_finite() or abs(value) >= _MAX_NUMBER):
            value = None
            flags.append("number_out_of_range")
        values[key] = value
    return values, flags


async def _store_sheet(db: AsyncSession, file: LabFile, grid: SheetGrid, sheet: Sheet, info: dict, projects: dict) -> None:
    project_id = await _get_or_create_project(db, projects, file.company_id, info["project"]) if info["project"] else None
    basis = "planned" if "planned" in (file.basis, info["basis"]) else "actual"
    row = LabSheet(
        id=uuid.uuid4(), file_id=file.id, sheet_index=grid.index, name=grid.name[:500], visibility=grid.visibility,
        kind=info["kind"], status=info["status"], reason=info["reason"], project_id=project_id, basis=basis,
        source=grid.source, n_rows=len(grid.rows), n_cols=max((len(r) for r in grid.rows), default=0),
        truncated=grid.truncated, grid=grid.rows, hidden_rows=sorted(grid.hidden_rows), coverage=info["coverage"],
        reconciliation=sheet.meta.get("reconciliation"),
        meta={k: v for k, v in sheet.meta.items() if k in ("time_scale", "max_hours", "money_scale")},
        warnings=sheet.warnings,
    )
    db.add(row)
    await db.flush()

    block_ids: dict[int, uuid.UUID] = {}
    for block in sheet.blocks:
        values, _ = _fit(LabBlock, {"declared_total": block.declared_total, "computed_total": block.computed_total})
        block_ids[id(block)] = block_id = uuid.uuid4()
        db.add(LabBlock(id=block_id, sheet_id=row.id, kind=block.kind, status=block.status, r0=block.r0, c0=block.c0,
                        r1=block.r1, c1=block.c1, fingerprint=block.fingerprint or None, note=block.note[:500] or None,
                        check_status=block.check, **values))
    await db.flush()

    for record in sheet.records:
        model = FACT_MODELS[record.dataset]
        values, flags = _fit(model, record.data)
        db.add(model(file_id=file.id, sheet_id=row.id, block_id=block_ids.get(id(record.block)), company_id=file.company_id,
                     project_id=project_id, basis=basis, period_start=file.period_start, period_end=file.period_end,
                     row_no=record.row, col_from=record.c0, col_to=record.c1, flags=record.flags + flags, **values))


def _stats(results: list[tuple[Sheet, dict]]) -> dict:
    cells = {"cells": 0, "extracted": 0, "ignored": 0, "unknown": 0}
    statuses: dict[str, int] = {}
    checks: dict[str, int] = {}
    records: dict[str, int] = {}
    for sheet, info in results:
        statuses[info["status"]] = statuses.get(info["status"], 0) + 1
        for key in cells:
            cells[key] += info["coverage"].get(key, 0)
        for record in sheet.records:
            records[record.dataset] = records.get(record.dataset, 0) + 1
        check = sheet.meta.get("reconciliation")
        if info["kind"] == "expense" and check:
            checks[check["status"]] = checks.get(check["status"], 0) + 1
    return {"sheets": len(results), "sheet_status": statuses, "cells": cells, "expense_checks": checks, "records": records}


async def _company_of_projects(db: AsyncSession, names: set[str]) -> uuid.UUID | None:
    """A file that names no company takes it from its workshops, when they all belong to one company already."""
    if not names:
        return None
    rows = await db.execute(select(LabProject.company_id).where(
        LabProject.name_norm.in_(names), LabProject.company_id.is_not(None)).distinct())
    found = rows.scalars().all()
    return found[0] if len(found) == 1 else None


async def _apply_identity(db: AsyncSession, file: LabFile, grids: list[SheetGrid], projects: set[str]) -> None:
    if not file.company_locked:
        name = detect.match_company(await _known_companies(db), file.filename, grids) or detect.company_from_titles(grids)
        file.company_id = (await get_or_create_company(db, name)).id if name else await _company_of_projects(db, projects)
    planned = is_planned(file.filename)
    file.basis = "planned" if planned else "actual"
    if file.period_locked:
        return
    reference = file.fallback_end or date.today()
    found = detect.detect_period(file.filename, grids, reference)
    if found is None and file.fallback_start and file.fallback_end:
        # A forecast uploaded with this week's report is about the following week.
        shift = timedelta(days=(file.fallback_end - file.fallback_start).days + 1) if planned else timedelta()
        found = (file.fallback_start + shift, file.fallback_end + shift)
    file.period_start, file.period_end = found if found else (None, None)


async def process_file(db: AsyncSession, file_id: uuid.UUID) -> None:
    file = await db.get(LabFile, file_id)
    if file is None:
        return
    file.status, file.error = "processing", None
    await db.commit()
    try:
        grids = await asyncio.to_thread(read_grids, file.stored_path)
        results = await asyncio.to_thread(extract_grids, grids, file.filename)
        await db.execute(delete(LabSheet).where(LabSheet.file_id == file.id))  # cascades to blocks and facts
        await _apply_identity(db, file, grids, {label(info["project"])[:500] for _, info in results if info["project"]})
        projects: dict[str, uuid.UUID] = {}
        for grid, (sheet, info) in zip(grids, results):
            await _store_sheet(db, file, grid, sheet, info, projects)
        file.stats = _stats(results)
        file.status, file.extractor_version = "ready", EXTRACTOR_VERSION
        file.processed_at = datetime.now(timezone.utc)
        await db.commit()
    except Exception as error:
        logger.exception("Data-lab processing failed for file %s", file_id)
        await db.rollback()
        file = await db.get(LabFile, file_id)
        if file is not None:
            file.status = "failed"
            file.error = str(getattr(error, "detail", None) or error)[:1000]
            file.processed_at = datetime.now(timezone.utc)
            await db.commit()


async def _run_process(file_id: uuid.UUID) -> None:
    async with async_session_factory() as db:
        await process_file(db, file_id)


async def _run_report_import(report_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    from app.features.data_lab import service

    async with async_session_factory() as db:
        result = await service.import_report_files(db, report_id=report_id, user_id=user_id)
        for file_id in result["queued"]:
            await process_file(db, file_id)


def process_file_sync(file_id: uuid.UUID) -> None:
    """RQ entry point."""
    asyncio.run(_run_process(file_id))


def import_report_sync(report_id: uuid.UUID, user_id: uuid.UUID | None = None) -> None:
    """RQ entry point: copy a volume report's files into the lab and process the new ones."""
    asyncio.run(_run_report_import(report_id, user_id))
