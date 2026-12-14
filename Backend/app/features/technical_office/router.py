"""Technical-office HTTP API. Thin handlers: filters in, service calls out.

Every route requires `technical_office_access`; the router is only registered at
all when `TECHNICAL_OFFICE_ENABLED=true` (see `app/main.py`).
"""

import asyncio
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from app.core.database import get_db
from app.core.dependencies import UserContext, get_current_user_context, require_technical_office_access
from sqlalchemy.ext.asyncio import AsyncSession

from . import service
from .export import CONTRACT_COLUMNS, INCOME_COLUMNS, STATEMENT_COLUMNS
from .letter import build_letter_context, render_income_letter, render_income_letters_pdf
from .models import IncomeWorkflow
from .schemas import (
    ContractCreate,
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

router = APIRouter(prefix="/technical-office", tags=["technical-office"], dependencies=[Depends(require_technical_office_access)])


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
@router.get("/contracts", response_model=ContractPage)
async def list_contracts(
    db: AsyncSession = Depends(get_db),
    q: str | None = None,
    project_id: uuid.UUID | None = None,
    province: str | None = None,
    employer: str | None = None,
    contractor_company: str | None = None,
    status: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_contracts(
        db, q=q, project_id=project_id, province=province, employer=employer,
        contractor_company=contractor_company, status=status, limit=limit, offset=offset,
    )


@router.post("/contracts", response_model=ContractRead, status_code=201)
async def create_contract(
    payload: ContractCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.create_contract(db, payload, context.id)


@router.get("/contracts/export")
async def export_contracts(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: AsyncSession = Depends(get_db),
    q: str | None = None,
    project_id: uuid.UUID | None = None,
    province: str | None = None,
    employer: str | None = None,
    contractor_company: str | None = None,
    status: str | None = None,
):
    filters = dict(q=q, project_id=project_id, province=province, employer=employer, contractor_company=contractor_company, status=status)
    rows = await service.contracts_export_rows(db, **filters)
    payload = await asyncio.to_thread(service.export_file, format, "قراردادها", CONTRACT_COLUMNS, rows)
    return _file_response(payload, f"contracts.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/contracts/{contract_id}", response_model=ContractDetail)
async def get_contract(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.get_contract(db, contract_id)


@router.patch("/contracts/{contract_id}", response_model=ContractRead)
async def update_contract(contract_id: uuid.UUID, payload: ContractUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_contract(db, contract_id, payload)


@router.delete("/contracts/{contract_id}", status_code=204)
async def delete_contract(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_contract(db, contract_id)
    return Response(status_code=204)


@router.get("/contracts/{contract_id}/income-summary", response_model=IncomeSummary)
async def contract_income_summary(contract_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.contract_income_summary(db, contract_id)


# ------------------------------------------------------------------ statements
@router.get("/statements", response_model=StatementPage)
async def list_statements(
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
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_statements(
        db, contract_id=contract_id, type=type, is_final=is_final, q=q, section=section, statement_no=statement_no, period=period, amount=amount,
        contractor_approved=contractor_approved, consultant_approved=consultant_approved,
        employer_approved=employer_approved, project=project, contract_no=contract_no, company=company,
        statement_count=statement_count, statements_amount=statements_amount, order_by=order_by, order=order, limit=limit, offset=offset,
    )


@router.get("/statements/grouped", response_model=StatementGroupPage)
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


@router.get("/statements/export")
async def export_statements(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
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
):
    filters = dict(contract_id=contract_id, type=type, is_final=is_final, q=q,
        section=section, statement_no=statement_no, period=period, amount=amount,
        contractor_approved=contractor_approved, consultant_approved=consultant_approved,
        employer_approved=employer_approved, project=project, contract_no=contract_no, company=company,
        statement_count=statement_count, statements_amount=statements_amount)
    rows = await service.statements_export_rows(db, **filters)
    payload = await asyncio.to_thread(service.export_file, format, "صورت‌وضعیت‌ها", STATEMENT_COLUMNS, rows)
    return _file_response(payload, f"statements.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/contracts/{contract_id}/statements", response_model=list[StatementRead])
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


@router.post("/contracts/{contract_id}/statements", response_model=StatementRead, status_code=201)
async def create_statement(contract_id: uuid.UUID, payload: StatementCreate, db: AsyncSession = Depends(get_db)):
    return await service.create_statement(db, contract_id, payload)


@router.patch("/statements/{statement_id}", response_model=StatementRead)
async def update_statement(statement_id: uuid.UUID, payload: StatementUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_statement(db, statement_id, payload)


@router.delete("/statements/{statement_id}", status_code=204)
async def delete_statement(statement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_statement(db, statement_id)
    return Response(status_code=204)


# --------------------------------------------------------------------- incomes
@router.get("/incomes", response_model=IncomePage)
async def list_incomes(
    db: AsyncSession = Depends(get_db),
    statement_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    workflow_status: str | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await service.list_incomes(
        db, statement_id=statement_id, contract_id=contract_id, workflow_status=workflow_status, q=q, limit=limit, offset=offset
    )


@router.post("/import/incomes", response_model=ImportReport)
async def import_incomes(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_incomes(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.get("/incomes/export")
async def export_incomes(
    format: str = Query("csv", pattern="^(csv|xlsx|pdf)$"),
    db: AsyncSession = Depends(get_db),
    statement_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    workflow_status: str | None = None,
    q: str | None = None,
):
    filters = dict(statement_id=statement_id, contract_id=contract_id, workflow_status=workflow_status, q=q)
    if format == "pdf":
        # One merged PDF with the printable worksheet of every filtered letter (first 100).
        triples = await service.income_letter_triples(db, limit=100, **filters)
        payload = await asyncio.to_thread(render_income_letters_pdf, triples)
        return _file_response(payload, "income-letters.pdf", "application/pdf")
    rows = await service.incomes_export_rows(db, **filters)
    payload = await asyncio.to_thread(service.export_file, format, "ثبت درآمد", INCOME_COLUMNS, rows)
    return _file_response(payload, f"incomes.{format}", "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/statements/{statement_id}/incomes", response_model=list[IncomeRead])
async def list_statement_incomes(statement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.list_statement_incomes(db, statement_id)


@router.post("/statements/{statement_id}/incomes", response_model=IncomeRead, status_code=201)
async def create_income(
    statement_id: uuid.UUID,
    payload: IncomeCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.create_income(db, statement_id, payload, context.id)


@router.patch("/incomes/{income_id}", response_model=IncomeRead)
async def update_income(income_id: uuid.UUID, payload: IncomeUpdate, db: AsyncSession = Depends(get_db)):
    return await service.update_income(db, income_id, payload)


@router.delete("/incomes/{income_id}", status_code=204)
async def delete_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_income(db, income_id)
    return Response(status_code=204)


@router.post("/incomes/{income_id}/finalize", response_model=IncomeRead)
async def finalize_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.set_workflow_status(db, income_id, IncomeWorkflow.FINAL)


@router.post("/incomes/{income_id}/unfinalize", response_model=IncomeRead)
async def unfinalize_income(income_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.set_workflow_status(db, income_id, IncomeWorkflow.DRAFT)


@router.get("/incomes/{income_id}/letter.pdf")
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
@router.post("/import/contracts", response_model=ImportReport)
async def import_contracts(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_contracts(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.post("/import/statements", response_model=ImportReport)
async def import_statements(
    file: UploadFile = File(...),
    dry_run: bool = True,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return await service.import_statements(db, data, file.filename, dry_run=dry_run, user_id=context.id)


@router.get("/import/template/{kind}")
async def import_template(kind: str, format: str = Query("csv", pattern="^(csv|xlsx)$")):
    from .export import template_csv, template_xlsx

    if kind not in ("contracts", "statements", "incomes"):
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Template kind not found")
    payload = await asyncio.to_thread(template_xlsx if format == "xlsx" else template_csv, kind)
    return _file_response(
        payload,
        f"template-{kind}.{format}",
        "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
