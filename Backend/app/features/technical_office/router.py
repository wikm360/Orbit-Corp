"""Technical-office HTTP API. Thin handlers: filters in, service calls out.

Every route requires `technical_office_access`; the router is only registered at
all when `TECHNICAL_OFFICE_ENABLED=true` (see `app/main.py`).
"""

import asyncio
import mimetypes
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import (
    UserContext,
    get_current_user_context,
    require_to_contracts_read,
    require_to_contracts_write,
    require_to_incomes_read,
    require_to_incomes_write,
    require_to_statements_read,
    require_to_statements_write,
)
from sqlalchemy.ext.asyncio import AsyncSession

from . import service
from .export import CONTRACT_COLUMNS, INCOME_COLUMNS, STATEMENT_COLUMNS
from .letter import build_letter_context, render_income_letter, render_income_letters_pdf
from .models import IncomeWorkflow
from .querying import ContractFilters, IncomeFilters, StatementFilters
from .schemas import (
    BulkWorkflowRequest,
    BulkWorkflowResult,
    ContractCreate,
    ContractFacets,
    ContractDetail,
    ContractPage,
    ContractRead,
    ContractUpdate,
    IncomeCreate,
    IncomePage,
    IncomeRead,
    IncomeSummary,
    IncomeUpdate,
    ImportReport,
    StatementCreate,
    StatementGroupPage,
    StatementPage,
    StatementRead,
    StatementUpdate,
)

router = APIRouter(prefix="/technical-office", tags=["technical-office"])


def _content_disposition(filename: str) -> str:
    # Persian-ish filenames must be RFC 5987 encoded; ASCII fallback keeps old clients happy.
    return f"attachment; filename*=UTF-8''{quote(filename)}"


def _file_response(payload: bytes, filename: str, media_type: str) -> Response:
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": _content_disposition(filename)},
    )


# ------------------------------------------------------------------- contracts
@router.get("/contracts", response_model=ContractPage, dependencies=[Depends(require_to_contracts_read)])
async def list_contracts(
    filters: ContractFilters = Depends(),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_contracts(db, limit=limit, offset=offset, **filters.as_kwargs())


@router.get("/contracts/facets", response_model=ContractFacets, dependencies=[Depends(require_to_contracts_read)])
async def contract_facets(db: AsyncSession = Depends(get_db)):
    """Distinct provinces/employers/companies/… for the filter dropdowns."""
    return await service.contract_facets(db)


@router.post("/contracts", response_model=ContractRead, status_code=201, dependencies=[Depends(require_to_contracts_write)])
async def create_contract(
    payload: ContractCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.create_contract(db, payload, context.id)


@router.get("/contracts/export", dependencies=[Depends(require_to_contracts_read)])
async def export_contracts(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    filters: ContractFilters = Depends(),
    db: AsyncSession = Depends(get_db),
):
    rows = await service.contracts_export_rows(db, **filters.as_kwargs())
    payload = await asyncio.to_thread(service.export_file, format, "قراردادها", CONTRACT_COLUMNS, rows)
    return _file_response(payload, f"contracts.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/contracts/{contract_id}", response_model=ContractDetail, dependencies=[Depends(require_to_contracts_read), Depends(require_to_statements_read), Depends(require_to_incomes_read)])
async def get_contract(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.get_contract(db, contract_id)


@router.patch("/contracts/{contract_id}", response_model=ContractRead, dependencies=[Depends(require_to_contracts_write)])
async def update_contract(contract_id: uuid.UUID, payload: ContractUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_contract(db, contract_id, payload)


@router.delete("/contracts/{contract_id}", status_code=204, dependencies=[Depends(require_to_contracts_write), Depends(require_to_statements_write), Depends(require_to_incomes_write)])
async def delete_contract(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_contract(db, contract_id)
    return Response(status_code=204)


@router.get("/contracts/{contract_id}/income-summary", response_model=IncomeSummary, dependencies=[Depends(require_to_contracts_read), Depends(require_to_incomes_read)])
async def contract_income_summary(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.contract_income_summary(db, contract_id)


# ------------------------------------------------------------------ statements
@router.get("/statements", response_model=StatementPage, dependencies=[Depends(require_to_statements_read)])
async def list_statements(
    filters: StatementFilters = Depends(),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_statements(db, limit=limit, offset=offset, **filters.as_kwargs())


@router.get("/statements/grouped", response_model=StatementGroupPage, dependencies=[Depends(require_to_statements_read), Depends(require_to_contracts_read)])
async def list_statements_grouped(
    db: AsyncSession = Depends(get_db),
    contract_id: uuid.UUID | None = None,
    type: str | None = None,
    is_final: bool | None = None,
    q: str | None = None,
    section: str | None = None,
    statement_no: str | None = None,
    period: str | None = None,
    amount: str | None = None,
    contractor_approved: bool | None = None,
    consultant_approved: bool | None = None,
    employer_approved: bool | None = None,
    project: str | None = None,
    contract_no: str | None = None,
    company: str | None = None,
    statement_count: int | None = Query(None, ge=0),
    statements_amount: str | None = None,
    order_by: str | None = None,
    order: str | None = None,
    limit: int = Query(25, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Grouped view of the statements page: contract rows, nested matching statements,
    plus `summary` totals over the whole filtered set (not only the visible page)."""
    return await service.list_statements_grouped(
        db, contract_id=contract_id, type=type, is_final=is_final, q=q, section=section, statement_no=statement_no, period=period, amount=amount,
        contractor_approved=contractor_approved, consultant_approved=consultant_approved,
        employer_approved=employer_approved, project=project, contract_no=contract_no, company=company,
        statement_count=statement_count, statements_amount=statements_amount, order_by=order_by, order=order, limit=limit, offset=offset,
    )


@router.get("/statements/export", dependencies=[Depends(require_to_statements_read)])
async def export_statements(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    filters: StatementFilters = Depends(),
    db: AsyncSession = Depends(get_db),
):
    rows = await service.statements_export_rows(db, **filters.as_kwargs())
    payload = await asyncio.to_thread(service.export_file, format, "صورت‌وضعیت‌ها", STATEMENT_COLUMNS, rows)
    return _file_response(payload, f"statements.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/contracts/{contract_id}/statements", response_model=list[StatementRead], dependencies=[Depends(require_to_contracts_read), Depends(require_to_statements_read)])
async def list_contract_statements(
    contract_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    type: str | None = None,
    is_final: bool | None = None,
    q: str | None = None,
    order_by: str | None = None,
    order: str | None = None,
):
    return await service.list_contract_statements(
        db, contract_id, type=type, is_final=is_final, q=q, order_by=order_by, order=order,
    )


@router.post("/contracts/{contract_id}/statements", response_model=StatementRead, status_code=201, dependencies=[Depends(require_to_contracts_read), Depends(require_to_statements_write)])
async def create_statement(contract_id: uuid.UUID, payload: StatementCreate, db: AsyncSession = Depends(get_db)):
    return await service.create_statement(db, contract_id, payload)


@router.patch("/statements/{statement_id}", response_model=StatementRead, dependencies=[Depends(require_to_statements_write)])
async def update_statement(statement_id: uuid.UUID, payload: StatementUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_statement(db, statement_id, payload)


@router.delete("/statements/{statement_id}", status_code=204, dependencies=[Depends(require_to_statements_write), Depends(require_to_incomes_write)])
async def delete_statement(statement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_statement(db, statement_id)
    return Response(status_code=204)


# --------------------------------------------------------------------- incomes
@router.get("/incomes", response_model=IncomePage, dependencies=[Depends(require_to_incomes_read)])
async def list_incomes(
    filters: IncomeFilters = Depends(),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_incomes(db, limit=limit, offset=offset, **filters.as_kwargs())


@router.post("/incomes/bulk-workflow", response_model=BulkWorkflowResult, dependencies=[Depends(require_to_incomes_write)])
async def bulk_income_workflow(payload: BulkWorkflowRequest, db: AsyncSession = Depends(get_db)):
    """Finalize or un-finalize many income letters in one call (the table's bulk action)."""
    status = IncomeWorkflow.FINAL if payload.action == "finalize" else IncomeWorkflow.DRAFT
    return await service.bulk_set_workflow(db, payload.income_ids, status)


@router.post("/import/incomes", response_model=ImportReport, dependencies=[Depends(require_to_incomes_write)])
async def import_incomes(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_incomes(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.get("/incomes/export", dependencies=[Depends(require_to_incomes_read)])
async def export_incomes(
    format: str = Query("csv", pattern="^(csv|xlsx|pdf)$"),
    filters: IncomeFilters = Depends(),
    db: AsyncSession = Depends(get_db),
):
    kwargs = filters.as_kwargs()
    if format == "pdf":
        # One merged PDF with the printable worksheet of every filtered letter (first 100).
        triples = await service.income_letter_triples(db, limit=100, **kwargs)
        payload = await asyncio.to_thread(render_income_letters_pdf, triples)
        return _file_response(payload, "income-letters.pdf", "application/pdf")
    rows = await service.incomes_export_rows(db, **kwargs)
    payload = await asyncio.to_thread(service.export_file, format, "ثبت درآمد", INCOME_COLUMNS, rows)
    return _file_response(payload, f"incomes.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/statements/{statement_id}/incomes", response_model=list[IncomeRead], dependencies=[Depends(require_to_statements_read), Depends(require_to_incomes_read)])
async def list_statement_incomes(statement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.list_statement_incomes(db, statement_id)


@router.post("/statements/{statement_id}/incomes", response_model=IncomeRead, status_code=201, dependencies=[Depends(require_to_statements_read), Depends(require_to_incomes_write)])
async def create_income(
    statement_id: uuid.UUID,
    payload: IncomeCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.create_income(db, statement_id, payload, context.id)


@router.patch("/incomes/{income_id}", response_model=IncomeRead, dependencies=[Depends(require_to_incomes_write)])
async def update_income(income_id: uuid.UUID, payload: IncomeUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_income(db, income_id, payload)


@router.put("/incomes/{income_id}/attachment", dependencies=[Depends(require_to_incomes_write)])
async def replace_income_attachment(
    income_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    data = await file.read(settings.max_upload_size_mb * 1024 * 1024 + 1)
    income = await service.replace_income_attachment(db, income_id, data, file.filename or "attachment", file.content_type)
    return income


@router.get("/incomes/{income_id}/attachment", dependencies=[Depends(require_to_incomes_read)])
async def get_income_attachment(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    from app.core.exceptions import NotFoundError
    from app.features.technical_office.models import ToIncomeRegistration

    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    path = service.income_attachment_path(income)
    payload = await asyncio.to_thread(path.read_bytes)
    guessed_type = mimetypes.guess_type(income.attachment_name or "")[0]
    media_type = guessed_type if guessed_type in {"application/pdf", "image/jpeg", "image/png", "image/gif", "image/webp"} else "application/octet-stream"
    inline_types = {"application/pdf", "image/jpeg", "image/png", "image/gif", "image/webp"}
    disposition = "inline" if media_type.lower() in inline_types else "attachment"
    return Response(
        content=payload,
        media_type=media_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(income.attachment_name or 'attachment')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/incomes/{income_id}/attachment", status_code=204, dependencies=[Depends(require_to_incomes_write)])
async def delete_income_attachment(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.remove_income_attachment(db, income_id)
    return Response(status_code=204)


@router.delete("/incomes/{income_id}", status_code=204, dependencies=[Depends(require_to_incomes_write)])
async def delete_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_income(db, income_id)
    return Response(status_code=204)


@router.post("/incomes/{income_id}/finalize", response_model=IncomeRead, dependencies=[Depends(require_to_incomes_write)])
async def finalize_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.set_workflow_status(db, income_id, IncomeWorkflow.FINAL)


@router.post("/incomes/{income_id}/unfinalize", response_model=IncomeRead, dependencies=[Depends(require_to_incomes_write)])
async def unfinalize_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.set_workflow_status(db, income_id, IncomeWorkflow.DRAFT)


@router.get("/incomes/{income_id}/letter.pdf", dependencies=[Depends(require_to_incomes_read)])
async def income_letter_pdf(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    from app.core.exceptions import NotFoundError
    from app.features.technical_office.models import ToContract, ToIncomeRegistration, ToStatement

    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    statement = await db.get(ToStatement, income.statement_id)
    contract = await db.get(ToContract, statement.contract_id)
    profile = await service.find_company_profile(db, contract.contractor_company)
    context = build_letter_context(income, statement, contract, profile)
    payload = await asyncio.to_thread(render_income_letter, context)
    filename = f"income-letter-{income.letter_no or str(income_id)}.pdf".replace("/", "-")
    return _file_response(payload, filename, "application/pdf")


# ---------------------------------------------------------------------- import
@router.post("/import/contracts", response_model=ImportReport, dependencies=[Depends(require_to_contracts_write)])
async def import_contracts(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_contracts(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.post("/import/statements", response_model=ImportReport, dependencies=[Depends(require_to_statements_write), Depends(require_to_contracts_write)])
async def import_statements(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_statements(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.get("/import/template/{kind}")
async def import_template(
    kind: str,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    context: UserContext = Depends(get_current_user_context),
):
    from app.core.exceptions import ForbiddenError

    write_capability = {
        "contracts": "technical_office.contracts.write",
        "statements": "technical_office.statements.write",
        "incomes": "technical_office.incomes.write",
    }.get(kind)
    if write_capability is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Template kind not found")
    if not context.has_capability(write_capability):
        raise ForbiddenError("Technical office write permission is required")

    from .export import template_csv, template_xlsx

    payload = await asyncio.to_thread(template_xlsx if format == "xlsx" else template_csv, kind)
    return _file_response(
        payload,
        f"template-{kind}.{format}",
        "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
