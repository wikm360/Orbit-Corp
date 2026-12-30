"""Business logic of the technical-office module (routers stay thin; this module commits).

- Money math lives in `calculation.compute_income_amounts`; this service decides when a
  deduction amount is computed from its rate and when an explicit amount is a manual
  override that survives later gross/rate changes.
- `cumulative_gross_before` is the sum of earlier statements of the same contract and type,
  regardless of statement or income finality.
- Fuzzy project matching for imports is text-only (`difflib`); it links an existing Orbit
  project when confident (≥0.90) and never creates one.
"""

import asyncio
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy import String, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.config import get_settings
from app.features.projects.models import Project

from . import export as export_module
from .calculation import compute_income_amounts
from .extraction import parse_contracts_csv, parse_incomes_csv, parse_statements_csv
from .models import ContractStatus, IncomeWorkflow, StatementSection, StatementType, ToContract, ToIncomeRegistration, ToStatement
from .querying import jalali_bound, jalali_key, number_key, split_values

# (rate field, amount field) pairs that derive from gross; VAT is treated the same way.
_RATE_AMOUNT_PAIRS = [
    ("insurance_rate", "insurance_amount"),
    ("goodwork_rate", "goodwork_amount"),
    ("commitment_rate", "commitment_amount"),
    ("vat_rate", "vat_amount"),
]
_PAGE_SIZE = 500
_IMPORT_MATCH_CONFIDENT = 0.90
_IMPORT_MATCH_SUSPICIOUS = 0.75
# The statements CSV carries no contractor column; implicit contracts get this placeholder company.
_UNKNOWN_COMPANY = "نامشخص"
_ATTACHMENT_DIR = "technical-office/income-attachments"
# Section filter value that selects statements without a «بخش».
_NO_SECTION = "بدون بخش"


def _parse_enum(cls, value: str, field_name: str):
    try:
        return cls(value)
    except ValueError as exc:
        raise BadRequestError(f"invalid {field_name}: {value}") from exc


# ----------------------------------------------------------------- serializers
def _contract_row(contract: ToContract) -> dict:
    return {
        "id": contract.id,
        "contract_no": contract.contract_no,
        "contractor_company": contract.contractor_company,
        "display_name": contract.display_name,
        "project_id": contract.project_id,
        "project_name": contract.project_name,
        "name": contract.name,
        "province": contract.province,
        "discipline": contract.discipline,
        "executive_field": contract.executive_field,
        "contract_date": contract.contract_date,
        "amount": contract.amount,
        "employer": contract.employer,
        "duration_months": contract.duration_months,
        "supervisor": contract.supervisor,
        "plan_code": contract.plan_code,
        "status": contract.status,
        "created_at": contract.created_at,
        "updated_at": contract.updated_at,
    }


def _statement_row(statement: ToStatement, contract: ToContract | None = None) -> dict:
    data = {
        "id": statement.id,
        "contract_id": statement.contract_id,
        "type": statement.type,
        "section": statement.section,
        "statement_no": statement.statement_no,
        "period_from": statement.period_from,
        "period_to": statement.period_to,
        "amount": statement.amount,
        "is_final": statement.is_final,
        "contractor_approved": statement.contractor_approved,
        "contractor_approved_at": statement.contractor_approved_at,
        "consultant_approved": statement.consultant_approved,
        "consultant_approved_at": statement.consultant_approved_at,
        "employer_approved": statement.employer_approved,
        "employer_approved_at": statement.employer_approved_at,
        "created_at": statement.created_at,
        "updated_at": statement.updated_at,
        "contract_no": None,
        "contract_display_name": None,
        "contractor_company": None,
        "project_name": None,
    }
    if contract is not None:
        data.update(
            contract_no=contract.contract_no,
            contract_display_name=contract.display_name,
            contractor_company=contract.contractor_company,
            project_name=contract.project_name,
        )
    return data


def _income_row(income: ToIncomeRegistration, statement: ToStatement | None = None, contract: ToContract | None = None) -> dict:
    data = {
        "id": income.id,
        "statement_id": income.statement_id,
        "letter_no": income.letter_no,
        "letter_date": income.letter_date,
        "gross_amount": income.gross_amount,
        "insurance_rate": income.insurance_rate,
        "insurance_amount": income.insurance_amount,
        "goodwork_rate": income.goodwork_rate,
        "goodwork_amount": income.goodwork_amount,
        "commitment_rate": income.commitment_rate,
        "commitment_amount": income.commitment_amount,
        "advance_amount": income.advance_amount,
        "net_paid_amount": income.net_paid_amount,
        "vat_rate": income.vat_rate,
        "vat_amount": income.vat_amount,
        "net_receivable_amount": income.net_receivable_amount,
        "cumulative_gross_before": income.cumulative_gross_before,
        "workflow_status": income.workflow_status,
        "attachment_name": income.attachment_name,
        "attachment_content_type": income.attachment_content_type,
        "attachment_size": income.attachment_size,
        "created_at": income.created_at,
        "updated_at": income.updated_at,
        "statement_type": None,
        "statement_section": None,
        "statement_no": None,
        "statement_period_from": None,
        "statement_period_to": None,
        "contract_id": None,
        "contract_no": None,
        "contract_display_name": None,
        "contractor_company": None,
        "project_name": None,
    }
    if statement is not None:
        data.update(statement_type=statement.type, statement_section=statement.section, statement_no=statement.statement_no, statement_period_from=statement.period_from, statement_period_to=statement.period_to)
    if contract is not None:
        data.update(
            contract_id=contract.id,
            contract_no=contract.contract_no,
            contract_display_name=contract.display_name,
            contractor_company=contract.contractor_company,
            project_name=contract.project_name,
        )
    return data


def income_attachment_path(income: ToIncomeRegistration) -> Path:
    """Resolve the stored relative path and reject tampered paths outside upload_dir."""
    root = Path(get_settings().upload_dir).resolve()
    path = (root / (income.attachment_path or "")).resolve()
    if not income.attachment_path or not path.is_relative_to(root) or not path.is_file():
        raise NotFoundError("Income attachment not found")
    return path


async def replace_income_attachment(db: AsyncSession, income_id: uuid.UUID, data: bytes, filename: str, content_type: str | None) -> dict:
    settings = get_settings()
    if len(data) > settings.max_upload_size_mb * 1024 * 1024:
        raise BadRequestError(f"Attachment exceeds the {settings.max_upload_size_mb} MB limit")
    if not data:
        raise BadRequestError("Attachment must not be empty")
    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")

    safe_name = Path(filename.replace("\\", "/")).name.strip()[:500] or "attachment"
    relative_path = f"{_ATTACHMENT_DIR}/{income_id}/{uuid.uuid4().hex}"
    root = Path(settings.upload_dir).resolve()
    destination = (root / relative_path).resolve()
    if not destination.is_relative_to(root):
        raise BadRequestError("Invalid attachment path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    old_relative_path = income.attachment_path
    try:
        await asyncio.to_thread(destination.write_bytes, data)
        income.attachment_path = relative_path
        income.attachment_name = safe_name
        income.attachment_content_type = (content_type or "application/octet-stream")[:200]
        income.attachment_size = len(data)
        await db.commit()
    except Exception:
        destination.unlink(missing_ok=True)
        await db.rollback()
        raise
    if old_relative_path:
        old_path = (root / old_relative_path).resolve()
        if old_path.is_relative_to(root) and old_path != destination:
            await asyncio.to_thread(old_path.unlink, missing_ok=True)
    await db.refresh(income)
    return _income_row(income)


async def remove_income_attachment(db: AsyncSession, income_id: uuid.UUID) -> None:
    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    old_relative_path = income.attachment_path
    income.attachment_path = None
    income.attachment_name = None
    income.attachment_content_type = None
    income.attachment_size = None
    await db.commit()
    if old_relative_path:
        root = Path(get_settings().upload_dir).resolve()
        old_path = (root / old_relative_path).resolve()
        if old_path.is_relative_to(root):
            await asyncio.to_thread(old_path.unlink, missing_ok=True)


async def _resolve_project_id(db: AsyncSession, project_id: uuid.UUID | None) -> uuid.UUID | None:
    """A provided project_id must exist (missing project → 404); None stays None (contract-only project)."""
    if project_id is None:
        return None
    if await db.get(Project, project_id) is None:
        raise NotFoundError("Project not found")
    return project_id


# ------------------------------------------------------------------- contracts
# Sortable columns of the contract list (whitelisted; `display_name` mirrors the model property).
_CONTRACT_ORDER_FIELDS = {
    "created_at": ToContract.created_at,
    "display_name": func.coalesce(ToContract.name, ToContract.project_name),
    "project_name": ToContract.project_name,
    "contract_no": ToContract.contract_no,
    "contractor_company": ToContract.contractor_company,
    "province": ToContract.province,
    "discipline": ToContract.discipline,
    "employer": ToContract.employer,
    "supervisor": ToContract.supervisor,
    "amount": ToContract.amount,
    "status": ToContract.status,
    "contract_date": jalali_key(ToContract.contract_date),
    "duration_months": ToContract.duration_months,
}


def _order_clause(fields: dict, order_by: str | None, order: str | None, default: str, tie_breaker) -> tuple:
    """Whitelisted ORDER BY with NULLs last in both directions and a stable tie-breaker.

    Several columns can be sorted at once: `order_by=amount,contract_date&order=desc,asc` (directions pair up
    with the columns in order; a missing direction means `desc`, the historical default).
    """
    keys = [part.strip() for part in (order_by or default).split(",") if part.strip()] or [default]
    directions = [part.strip() for part in (order or "").split(",")]
    clauses = []
    for index, key in enumerate(keys):
        column = fields.get(key)
        if column is None:
            raise BadRequestError(f"invalid order_by: {key}")
        direction = (directions[index] if index < len(directions) and directions[index] else "desc")
        if direction not in ("asc", "desc"):
            raise BadRequestError(f"invalid order: {direction}")
        clauses.append((column.desc() if direction == "desc" else column.asc()).nulls_last())
    return (*clauses, tie_breaker)


def _contract_conditions(
    *,
    q: str | None = None,
    project_id: uuid.UUID | None = None,
    province: str | None = None,
    employer: str | None = None,
    contractor_company: str | None = None,
    discipline: str | None = None,
    executive_field: str | None = None,
    supervisor: str | None = None,
    status: str | None = None,
    amount_min: Decimal | None = None,
    amount_max: Decimal | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list:
    conditions = []
    if q:
        pattern = f"%{q}%"
        conditions.append(
            ToContract.contract_no.ilike(pattern)
            | ToContract.project_name.ilike(pattern)
            | ToContract.name.ilike(pattern)
            | ToContract.contractor_company.ilike(pattern)
        )
    if project_id is not None:
        conditions.append(ToContract.project_id == project_id)
    for column, value in (
        (ToContract.province, province),
        (ToContract.employer, employer),
        (ToContract.contractor_company, contractor_company),
        (ToContract.discipline, discipline),
        (ToContract.executive_field, executive_field),
        (ToContract.supervisor, supervisor),
    ):
        if value:
            conditions.append(column.ilike(f"%{value}%"))
    statuses = split_values(status)
    if statuses:
        conditions.append(ToContract.status.in_([_parse_enum(ContractStatus, item, "status") for item in statuses]))
    if amount_min is not None:
        conditions.append(ToContract.amount >= amount_min)
    if amount_max is not None:
        conditions.append(ToContract.amount <= amount_max)
    lower, upper = jalali_bound(date_from, "date_from"), jalali_bound(date_to, "date_to")
    if lower:
        conditions.append(jalali_key(ToContract.contract_date) >= lower)
    if upper:
        conditions.append(jalali_key(ToContract.contract_date) <= upper)
    return conditions


async def _contracts_summary(db: AsyncSession, conditions: list) -> dict:
    """Counts by status and the amount sum over the ENTIRE filtered contract set."""
    rows = (
        await db.execute(
            select(ToContract.status, func.count(), func.coalesce(func.sum(ToContract.amount), Decimal("0")))
            .where(*conditions)
            .group_by(ToContract.status)
        )
    ).all()
    summary = {"total_count": 0, "active_count": 0, "closed_count": 0, "cancelled_count": 0, "amount_total": Decimal("0")}
    for status, count, amount in rows:
        summary["total_count"] += count
        summary["amount_total"] += amount
        summary[f"{status.value}_count"] = count
    return summary


async def list_contracts(
    db: AsyncSession,
    *,
    order_by: str | None = None,
    order: str | None = None,
    limit: int = 50,
    offset: int = 0,
    with_summary: bool = True,
    **filters,
) -> dict:
    conditions = _contract_conditions(**filters)
    query = (
        select(ToContract)
        .where(*conditions)
        .order_by(*_order_clause(_CONTRACT_ORDER_FIELDS, order_by, order, "created_at", ToContract.id))
    )
    page = await _page(db, query, limit, offset, lambda row: _contract_row(row[0]))
    if with_summary:
        page["summary"] = await _contracts_summary(db, conditions)
    return page


async def contract_facets(db: AsyncSession) -> dict:
    """Distinct values for the filter dropdowns (free-text filters need to know what exists)."""

    async def distinct(column) -> list[str]:
        rows = await db.execute(select(column).where(column.is_not(None), column != "").distinct().order_by(column))
        return [value for (value,) in rows.all()]

    return {
        "provinces": await distinct(ToContract.province),
        "employers": await distinct(ToContract.employer),
        "contractor_companies": await distinct(ToContract.contractor_company),
        "disciplines": await distinct(ToContract.discipline),
        "executive_fields": await distinct(ToContract.executive_field),
        "supervisors": await distinct(ToContract.supervisor),
    }


async def _page(db: AsyncSession, query, limit: int, offset: int, serializer) -> dict:
    limit = max(1, min(limit, _PAGE_SIZE))
    offset = max(0, offset)
    rows = (await db.execute(query.limit(limit).offset(offset))).all()
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    return {"items": [serializer(r) for r in rows], "total": total or 0}


async def get_contract(db: AsyncSession, contract_id: uuid.UUID) -> dict:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    data = _contract_row(contract)
    data["statement_count"] = await db.scalar(
        select(func.count()).select_from(ToStatement).where(ToStatement.contract_id == contract_id)
    ) or 0
    totals = (
        await db.execute(
            select(func.sum(ToIncomeRegistration.gross_amount), func.sum(ToIncomeRegistration.net_receivable_amount))
            .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
            .where(ToStatement.contract_id == contract_id, ToIncomeRegistration.workflow_status == IncomeWorkflow.FINAL)
        )
    ).one()
    data["final_gross_total"] = totals[0] or Decimal("0")
    data["final_net_total"] = totals[1] or Decimal("0")
    return data


async def create_contract(db: AsyncSession, payload, user_id: uuid.UUID) -> dict:
    await _ensure_contract_unique(db, payload.contract_no, payload.contractor_company)
    await _resolve_project_id(db, payload.project_id)
    contract = ToContract(**payload.model_dump(), created_by=user_id)
    db.add(contract)
    await db.commit()
    await db.refresh(contract)
    return _contract_row(contract)


async def _ensure_contract_unique(db: AsyncSession, contract_no: str, contractor_company: str, exclude: uuid.UUID | None = None) -> None:
    query = select(ToContract.id).where(
        ToContract.contract_no == contract_no, ToContract.contractor_company == contractor_company
    )
    if exclude is not None:
        query = query.where(ToContract.id != exclude)
    if await db.scalar(query) is not None:
        raise ConflictError("Contract already exists")


async def update_contract(db: AsyncSession, contract_id: uuid.UUID, payload) -> dict:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    changes = payload.model_dump(exclude_unset=True)
    if "project_id" in changes:
        await _resolve_project_id(db, changes["project_id"])
    new_no = changes.get("contract_no", contract.contract_no)
    new_company = changes.get("contractor_company", contract.contractor_company)
    if (new_no, new_company) != (contract.contract_no, contract.contractor_company):
        await _ensure_contract_unique(db, new_no, new_company, exclude=contract_id)
    for key, value in changes.items():
        setattr(contract, key, value)
    await db.commit()
    await db.refresh(contract)
    return _contract_row(contract)


async def delete_contract(db: AsyncSession, contract_id: uuid.UUID) -> None:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    await db.delete(contract)
    await db.commit()


# ------------------------------------------------------------------ statements
# Sortable columns for statement lists (query params are whitelisted, never raw input).
_STATEMENT_ORDER_FIELDS = {
    "created_at": ToStatement.created_at,
    "statement_no": number_key(ToStatement.statement_no),
    "amount": ToStatement.amount,
    "type": ToStatement.type,
    "is_final": ToStatement.is_final,
    "period_from": jalali_key(ToStatement.period_from),
    "period_to": jalali_key(ToStatement.period_to),
    "project_name": func.coalesce(ToContract.project_name, ToContract.name),
    "contract_no": ToContract.contract_no,
    "contractor_company": ToContract.contractor_company,
}


# Order of sections within one type in the default listing.
_SECTION_ORDER = [
    StatementSection.EXECUTION,
    StatementSection.ENGINEERING,
    StatementSection.PURCHASE,
    StatementSection.AR2,
    StatementSection.WASTE,
    StatementSection.MINE_CLEARANCE,
]


def _default_statement_order() -> tuple:
    """Contract by contract; inside each: type, then section, then statement number."""
    return (
        _STATEMENT_ORDER_FIELDS["project_name"].asc().nulls_last(),
        ToContract.contract_no.asc(),
        ToContract.id,
        case(*((ToStatement.type == kind, index) for index, kind in enumerate(StatementType)), else_=len(StatementType)),
        case(*((ToStatement.section == section, index) for index, section in enumerate(_SECTION_ORDER)), else_=len(_SECTION_ORDER)),
        _STATEMENT_ORDER_FIELDS["statement_no"].asc().nulls_last(),
        ToStatement.statement_no,
        ToStatement.id,
    )


def _statement_order(order_by: str | None, order: str | None) -> tuple:
    """Order clause for statement lists (callers join ToContract); no `order_by` = the default register order."""
    if not order_by or order_by == "default":
        return _default_statement_order()
    return _order_clause(_STATEMENT_ORDER_FIELDS, order_by, order, "default", ToStatement.id)


# Approval chain: پیمانکار → مشاور → کارفرما. `pending_*` selects the statements waiting on that stage.
_APPROVAL_FILTERS = {
    "pending": lambda: ~(ToStatement.contractor_approved & ToStatement.consultant_approved & ToStatement.employer_approved),
    "pending_contractor": lambda: ~ToStatement.contractor_approved,
    "pending_consultant": lambda: ToStatement.contractor_approved & ~ToStatement.consultant_approved,
    "pending_employer": lambda: ToStatement.consultant_approved & ~ToStatement.employer_approved,
    "approved": lambda: ToStatement.contractor_approved & ToStatement.consultant_approved & ToStatement.employer_approved,
}


def _statement_conditions(
    *,
    contract_id: uuid.UUID | None = None,
    type: str | None = None,
    section: str | None = None,
    is_final: bool | None = None,
    q: str | None = None,
    statement_no: str | None = None,
    period: str | None = None,
    amount: str | None = None,
    contractor_approved: bool | None = None,
    consultant_approved: bool | None = None,
    employer_approved: bool | None = None,
    project: str | None = None,
    contract_no: str | None = None,
    company: str | None = None,
    project_name: str | None = None,
    contractor_company: str | None = None,
    approval: str | None = None,
    amount_min: Decimal | None = None,
    amount_max: Decimal | None = None,
    period_from: str | None = None,
    period_to: str | None = None,
) -> list:
    """Shared conditions used by lists, grouped view, summaries, and file exports.

    Accepts the union of both filter dialects: substring/flag params (`period`, `amount`,
    explicit approvals, `project`, `company`) and the ranged/bucketed params (`period_from/..`,
    `amount_min/..`, `approval` buckets, `project_name`, `contractor_company`) so the grouped
    endpoint, the column-filter model and the exports stay on one code path.
    """
    conditions = []
    if contract_id is not None:
        conditions.append(ToStatement.contract_id == contract_id)
    types = split_values(type)
    if types:
        conditions.append(ToStatement.type.in_([_parse_enum(StatementType, item, "type") for item in types]))
    sections = split_values(section)
    if sections:
        matches = ToStatement.section.in_(
            [_parse_enum(StatementSection, item, "section") for item in sections if item != _NO_SECTION]
        )
        if _NO_SECTION in sections:
            matches = matches | ToStatement.section.is_(None)
        conditions.append(matches)
    if is_final is not None:
        conditions.append(ToStatement.is_final == is_final)
    if statement_no:
        conditions.append(ToStatement.statement_no.ilike(f"%{statement_no}%"))
    if period:
        pattern = f"%{period}%"
        conditions.append(ToStatement.period_from.ilike(pattern) | ToStatement.period_to.ilike(pattern))
    if amount:
        conditions.append(cast(ToStatement.amount, String).ilike(f"%{amount}%"))
    for column, value in (
        (ToStatement.contractor_approved, contractor_approved),
        (ToStatement.consultant_approved, consultant_approved),
        (ToStatement.employer_approved, employer_approved),
    ):
        if value is not None:
            conditions.append(column == value)
    if project:
        pattern = f"%{project}%"
        conditions.append(ToContract.project_name.ilike(pattern) | ToContract.name.ilike(pattern))
    if contract_no:
        conditions.append(ToContract.contract_no.ilike(f"%{contract_no}%"))
    if company:
        conditions.append(ToContract.contractor_company.ilike(f"%{company}%"))
    if project_name:
        conditions.append(ToContract.project_name.ilike(f"%{project_name}%") | ToContract.name.ilike(f"%{project_name}%"))
    if contractor_company:
        conditions.append(ToContract.contractor_company.ilike(f"%{contractor_company}%"))
    if approval:
        build = _APPROVAL_FILTERS.get(approval)
        if build is None:
            raise BadRequestError(f"invalid approval: {approval}")
        conditions.append(build())
    if amount_min is not None:
        conditions.append(ToStatement.amount >= amount_min)
    if amount_max is not None:
        conditions.append(ToStatement.amount <= amount_max)
    lower, upper = jalali_bound(period_from, "period_from"), jalali_bound(period_to, "period_to")
    if lower:
        conditions.append(jalali_key(ToStatement.period_to) >= lower)
    if upper:
        conditions.append(jalali_key(ToStatement.period_to) <= upper)
    if q:
        pattern = f"%{q}%"
        conditions.append(
            (ToStatement.statement_no.ilike(pattern))
            | (ToContract.contract_no.ilike(pattern))
            | (ToContract.project_name.ilike(pattern))
            | (ToContract.name.ilike(pattern))
        )
    return conditions


def _matching_contracts_query(conditions: list, statement_count: int | None, statements_amount: str | None):
    query = (
        select(ToStatement.contract_id)
        .join(ToContract, ToContract.id == ToStatement.contract_id)
        .where(*conditions)
        .group_by(ToStatement.contract_id)
    )
    if statement_count is not None:
        query = query.having(func.count(ToStatement.id) == statement_count)
    if statements_amount:
        query = query.having(cast(func.sum(ToStatement.amount), String).ilike(f"%{statements_amount}%"))
    return query


async def _statements_summary(db: AsyncSession, conditions: list) -> dict:
    """Counts/sums over the ENTIRE filtered statement set, split by type and finality.

    The statements page shows these at the bottom, so they must be independent of
    limit/offset — aggregating only the visible page would silently under-report.
    """
    rows = (
        await db.execute(
            select(
                ToStatement.type,
                func.count(),
                func.coalesce(func.sum(ToStatement.amount), Decimal("0")),
                func.count().filter(ToStatement.is_final),
                func.coalesce(func.sum(ToStatement.amount).filter(ToStatement.is_final), Decimal("0")),
            )
            .join(ToContract, ToContract.id == ToStatement.contract_id)
            .where(*conditions)
            .group_by(ToStatement.type)
        )
    ).all()
    by_type = {
        kind: {"type": kind, "count": 0, "amount": Decimal("0"), "final_count": 0, "final_amount": Decimal("0")}
        for kind in StatementType
    }
    total_count, total_amount = 0, Decimal("0")
    final_count, final_amount = 0, Decimal("0")
    for kind, count_, amount_, final_count_, final_amount_ in rows:
        by_type[kind] = {"type": kind, "count": count_, "amount": amount_, "final_count": final_count_, "final_amount": final_amount_}
        total_count += count_
        total_amount += amount_
        final_count += final_count_
        final_amount += final_amount_
    return {
        "total_count": total_count,
        "total_amount": total_amount,
        "final_count": final_count,
        "final_amount": final_amount,
        "non_final_count": total_count - final_count,
        "non_final_amount": total_amount - final_amount,
        "by_type": [by_type[kind] for kind in StatementType],
    }


async def list_statements(
    db: AsyncSession,
    *,
    order_by: str | None = None,
    order: str | None = None,
    limit: int = 50,
    offset: int = 0,
    with_summary: bool = True,
    statement_count: int | None = None,
    statements_amount: str | None = None,
    **filters,
) -> dict:
    """Global statement list with parent info (the standalone frontend page) and whole-set totals."""
    conditions = _statement_conditions(**filters)
    query = (
        select(ToStatement, ToContract)
        .join(ToContract, ToContract.id == ToStatement.contract_id)
        .where(*conditions)
        .order_by(*_statement_order(order_by, order))
    )
    matching = None
    if statement_count is not None or statements_amount:
        matching = _matching_contracts_query(conditions, statement_count, statements_amount)
        query = query.where(ToStatement.contract_id.in_(matching))
    page = await _page(db, query, limit, offset, lambda row: _statement_row(row[0], row[1]))
    if with_summary:
        summary_conditions = [*conditions]
        if matching is not None:
            summary_conditions.append(ToStatement.contract_id.in_(matching))
        page["summary"] = await _statements_summary(db, summary_conditions)
    return page


async def list_contract_statements(
    db: AsyncSession,
    contract_id: uuid.UUID,
    *,
    type: str | None = None,
    is_final: bool | None = None,
    q: str | None = None,
    order_by: str | None = None,
    order: str | None = None,
) -> list[dict]:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    rows = (
        await db.execute(
            select(ToStatement)
            .join(ToContract, ToContract.id == ToStatement.contract_id)
            .where(
                ToStatement.contract_id == contract_id,
                *_statement_conditions(contract_id=None, type=type, is_final=is_final, q=q),
            )
            .order_by(*_statement_order(order_by, order))
        )
    ).scalars().all()
    return [_statement_row(s, contract) for s in rows]


async def list_statements_grouped(
    db: AsyncSession,
    *,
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
    statement_count: int | None = None,
    statements_amount: str | None = None,
    order_by: str | None = None,
    order: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Grouped statements view: one row per contract with its matching statements nested.

    Pagination runs on contract rows; `summary` aggregates the WHOLE filtered set so the
    page-end totals stay correct regardless of which contracts are visible.
    """
    conditions = _statement_conditions(contract_id=contract_id, type=type, is_final=is_final, q=q,
        section=section, statement_no=statement_no, period=period, amount=amount,
        contractor_approved=contractor_approved, consultant_approved=consultant_approved,
        employer_approved=employer_approved, project=project, contract_no=contract_no, company=company)
    matching_contracts = _matching_contracts_query(conditions, statement_count, statements_amount)
    page = await _page(
        db,
        select(ToContract)
        .where(ToContract.id.in_(matching_contracts))
        .order_by(ToContract.created_at.desc(), ToContract.id),
        limit,
        offset,
        lambda row: row[0],
    )

    groups = []
    contracts = page["items"]
    if contracts:
        # One query for the page's statements (no N+1), grouped in Python.
        statement_rows = (
            await db.execute(
                select(ToStatement)
                .join(ToContract, ToContract.id == ToStatement.contract_id)
                .where(ToStatement.contract_id.in_([c.id for c in contracts]), *conditions)
                .order_by(*_statement_order(order_by, order))
            )
        ).scalars().all()
        by_contract: dict[uuid.UUID, list[ToStatement]] = {}
        for statement in statement_rows:
            by_contract.setdefault(statement.contract_id, []).append(statement)
        for contract in contracts:
            statements = by_contract.get(contract.id, [])
            groups.append(
                {
                    "contract": _contract_row(contract),
                    "statement_count": len(statements),
                    "statements_amount": sum((s.amount for s in statements), Decimal("0")),
                    "statements": [_statement_row(s, contract) for s in statements],
                }
            )

    summary_conditions = [*conditions]
    if statement_count is not None or statements_amount:
        summary_conditions.append(ToStatement.contract_id.in_(matching_contracts))
    return {"items": groups, "total": page["total"], "summary": await _statements_summary(db, summary_conditions)}


def _valid_jalali(value: str | None) -> bool:
    """Quick shape check (YYYY/MM/DD, year 1300-1500) — enough to order period dates."""
    import re

    if not value:
        return False
    match = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", value.strip())
    return bool(match) and 1300 <= int(match.group(1)) <= 1500


def _period_sort_key(value: str | None):
    """Zero-padded sortable key for jalali strings; invalid/missing values sort last."""
    if not _valid_jalali(value):
        return (1, "")
    year, month, day = value.strip().split("/")[0], value.strip().split("/")[1], value.strip().split("/")[2]
    return (0, f"{year.zfill(4)}/{month.zfill(2)}/{day.zfill(2)}")


async def _series_statements(db: AsyncSession, contract_id: uuid.UUID, type_, section: StatementSection | None, *, ambiguous: bool = False) -> list[ToStatement]:
    """Statements that are chained and summed together.

    A statement without a section counts as «اجرا» while its number is unique in the contract and type.
    With a repeated number its real section is unknown, so those form a separate (`ambiguous`) series.
    """
    rows = (
        await db.execute(select(ToStatement).where(ToStatement.contract_id == contract_id, ToStatement.type == type_))
    ).scalars().all()
    if section not in (None, StatementSection.EXECUTION):
        return [row for row in rows if row.section == section]
    numbers = Counter(row.statement_no for row in rows)
    if ambiguous:
        return [row for row in rows if row.section is None and numbers[row.statement_no] > 1]
    return [
        row for row in rows
        if row.section == StatementSection.EXECUTION or (row.section is None and numbers[row.statement_no] == 1)
    ]


async def _derive_period_from(db: AsyncSession, contract_id: uuid.UUID, type_, section: StatementSection, exclude_id: uuid.UUID | None = None) -> str | None:
    """از تاریخ of a new statement = تا تاریخ of the previous same-type statement (latest valid date)."""
    rows = await _series_statements(db, contract_id, type_, section)
    dated = [row.period_to for row in rows if row.id != exclude_id and _valid_jalali(row.period_to)]
    if not dated:
        return None
    return max(dated, key=_period_sort_key)


def _stamp_approvals(data: dict) -> dict:
    """A freshly ticked approval without an explicit date is stamped now (office workflow)."""
    for party in ("contractor", "consultant", "employer"):
        flag, at = f"{party}_approved", f"{party}_approved_at"
        if data.get(flag):
            data[at] = data.get(at) or datetime.now(timezone.utc)
        else:
            data[at] = None
    return data


async def create_statement(db: AsyncSession, contract_id: uuid.UUID, payload) -> dict:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    await _ensure_statement_unique(db, contract_id, payload.type, payload.section, payload.statement_no)
    data = payload.model_dump()
    if not data.get("period_from"):
        # «از تاریخ» = تا تاریخ of the previous same-type statement; for the first statement of a
        # type it is the contract date (office rule). The user enters only تا تاریخ.
        data["period_from"] = await _derive_period_from(db, contract_id, payload.type, payload.section) or contract.contract_date
    statement = ToStatement(contract_id=contract_id, **_stamp_approvals(data))
    db.add(statement)
    await db.flush()
    await _refresh_cumulative_snapshots(db, contract_id, statement.type, statement.section)
    await db.commit()
    await db.refresh(statement)
    return _statement_row(statement, contract)


async def _ensure_statement_unique(db: AsyncSession, contract_id: uuid.UUID, type_, section, statement_no: str, exclude: uuid.UUID | None = None) -> None:
    if section is None:
        return  # without a section, a repeated number may belong to different sections
    query = select(ToStatement.id).where(
        ToStatement.contract_id == contract_id, ToStatement.type == type_,
        ToStatement.section == section, ToStatement.statement_no == statement_no
    )
    if exclude is not None:
        query = query.where(ToStatement.id != exclude)
    if await db.scalar(query) is not None:
        raise ConflictError("Statement already exists")


async def update_statement(db: AsyncSession, statement_id: uuid.UUID, payload) -> dict:
    statement = await db.get(ToStatement, statement_id)
    if statement is None:
        raise NotFoundError("Statement not found")
    previous_type, previous_section = statement.type, statement.section
    changes = payload.model_dump(exclude_unset=True)
    new_type = changes.get("type", statement.type)
    new_section = changes.get("section", statement.section)
    new_no = changes.get("statement_no", statement.statement_no)
    if (new_type, new_section, new_no) != (statement.type, statement.section, statement.statement_no):
        await _ensure_statement_unique(db, statement.contract_id, new_type, new_section, new_no, exclude=statement_id)
    for party in ("contractor", "consultant", "employer"):
        flag, at = f"{party}_approved", f"{party}_approved_at"
        new_flag = changes.get(flag, getattr(statement, flag))
        if new_flag and not getattr(statement, flag) and getattr(statement, at) is None and changes.get(at) is None:
            changes[at] = datetime.now(timezone.utc)  # ticking the checkbox stamps the date
        if new_flag is False and flag in changes:
            changes[at] = None
    for key, value in changes.items():
        setattr(statement, key, value)
    await db.flush()
    await _refresh_cumulative_snapshots(db, statement.contract_id, previous_type, previous_section)
    if (statement.type, statement.section) != (previous_type, previous_section):
        await _refresh_cumulative_snapshots(db, statement.contract_id, statement.type, statement.section)
    await db.commit()
    await db.refresh(statement)
    return _statement_row(statement, await db.get(ToContract, statement.contract_id))


async def delete_statement(db: AsyncSession, statement_id: uuid.UUID) -> None:
    statement = await db.get(ToStatement, statement_id)
    if statement is None:
        raise NotFoundError("Statement not found")
    contract_id, statement_type, section = statement.contract_id, statement.type, statement.section
    await db.delete(statement)
    await db.flush()
    await _refresh_cumulative_snapshots(db, contract_id, statement_type, section)
    await db.commit()


# --------------------------------------------------------------------- incomes
def _norm_company(name: str | None) -> str:
    """Company-name matcher: «شرکت محورگستر نصر» and «شرکت محور گستر نصر» are the same firm."""
    import re as _re

    return _re.sub(r"[\s\u200c]+", "", name or "")


async def find_company_profile(db: AsyncSession, company: str | None):
    """Match ignoring spaces/ZWNJ — the workbooks spell company names loosely and the seed
    contains both twins («شرکت محورگستر نصر» / «شرکت محور گستر نصر»). Among the matches,
    the variant that actually carries letterhead data (logo/registration) wins."""
    from app.features.technical_office.models import ToCompanyProfile

    if not company:
        return None
    profiles = (await db.execute(select(ToCompanyProfile))).scalars().all()
    target = _norm_company(company)
    matches = [p for p in profiles if _norm_company(p.name) == target]
    if not matches:
        return None
    return max(matches, key=lambda p: (p.logo_path is not None, bool(p.registration_no), p.name == company))


async def _assign_letter_identity(
    db: AsyncSession,
    statement: ToStatement,
    contract: ToContract,
    letter_no: str | None,
    letter_date: str | None,
    staged: dict | None = None,
) -> tuple[str | None, str | None]:
    """شماره نامه = «{سال دوره}-د-{شماره درآمد}» (per company+year), تاریخ = تاریخ صدور.

    Blank fields are filled automatically; explicit values are kept as typed.
    """
    from datetime import datetime, timezone

    from .jalali import jalali_datetime

    today = jalali_datetime(datetime.now(timezone.utc))
    if letter_no and letter_date:
        return letter_no, letter_date
    year = ""
    if _valid_jalali(statement.period_to):
        year = statement.period_to.strip()[:4]
    elif _valid_jalali(letter_date or ""):
        year = (letter_date or "").strip()[:4]
    else:
        year = today[:4]
    if not letter_no:
        prefix = f"{year}-د-"
        rows = (
            await db.execute(
                select(ToIncomeRegistration.letter_no)
                .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
                .join(ToContract, ToContract.id == ToStatement.contract_id)
                .where(ToContract.contractor_company == contract.contractor_company, ToIncomeRegistration.letter_no.is_not(None))
            )
        ).scalars().all()
        max_seq = 0
        for existing in rows:
            if existing.startswith(prefix):
                tail = existing[len(prefix):]
                if tail.isdigit():
                    max_seq = max(max_seq, int(tail))
        cache = staged or {}
        cache_key = ("seq", contract.contractor_company, year)
        max_seq = max(max_seq, cache.get(cache_key, 0))
        next_seq = max_seq + 1
        cache[cache_key] = next_seq
        letter_no = f"{prefix}{next_seq:03d}"
    return letter_no, letter_date or today
async def list_statement_incomes(db: AsyncSession, statement_id: uuid.UUID) -> list[dict]:
    statement = await db.get(ToStatement, statement_id)
    if statement is None:
        raise NotFoundError("Statement not found")
    rows = (
        await db.execute(
            select(ToIncomeRegistration)
            .where(ToIncomeRegistration.statement_id == statement_id)
            .order_by(ToIncomeRegistration.created_at)
        )
    ).scalars().all()
    contract = await db.get(ToContract, statement.contract_id)
    return [_income_row(i, statement, contract) for i in rows]


# Sortable columns of the income list (whitelisted).
_INCOME_ORDER_FIELDS = {
    "created_at": ToIncomeRegistration.created_at,
    "letter_no": ToIncomeRegistration.letter_no,
    "letter_date": jalali_key(ToIncomeRegistration.letter_date),
    "gross_amount": ToIncomeRegistration.gross_amount,
    "net_paid_amount": ToIncomeRegistration.net_paid_amount,
    "vat_amount": ToIncomeRegistration.vat_amount,
    "net_receivable_amount": ToIncomeRegistration.net_receivable_amount,
    "workflow_status": ToIncomeRegistration.workflow_status,
    "statement_type": ToStatement.type,
    "project_name": func.coalesce(ToContract.project_name, ToContract.name),
    "contract_no": ToContract.contract_no,
    "contractor_company": ToContract.contractor_company,
}


def _income_conditions(
    *,
    statement_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    workflow_status: str | None = None,
    q: str | None = None,
    letter_no: str | None = None,
    contract_no: str | None = None,
    project_name: str | None = None,
    contractor_company: str | None = None,
    statement_type: str | None = None,
    gross_min: Decimal | None = None,
    gross_max: Decimal | None = None,
    net_receivable_min: Decimal | None = None,
    net_receivable_max: Decimal | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list:
    """WHERE conditions of the income lists; callers join ToStatement and ToContract."""
    conditions = []
    if statement_id is not None:
        conditions.append(ToIncomeRegistration.statement_id == statement_id)
    if contract_id is not None:
        conditions.append(ToStatement.contract_id == contract_id)
    workflows = split_values(workflow_status)
    if workflows:
        conditions.append(
            ToIncomeRegistration.workflow_status.in_([_parse_enum(IncomeWorkflow, item, "workflow_status") for item in workflows])
        )
    if q:
        pattern = f"%{q}%"
        conditions.append(
            ToIncomeRegistration.letter_no.ilike(pattern)
            | ToStatement.statement_no.ilike(pattern)
            | ToContract.contract_no.ilike(pattern)
            | ToContract.project_name.ilike(pattern)
            | ToContract.name.ilike(pattern)
            | ToContract.contractor_company.ilike(pattern)
        )
    if letter_no:
        conditions.append(ToIncomeRegistration.letter_no.ilike(f"%{letter_no}%"))
    if contract_no:
        conditions.append(ToContract.contract_no.ilike(f"%{contract_no}%"))
    if project_name:
        conditions.append(ToContract.project_name.ilike(f"%{project_name}%") | ToContract.name.ilike(f"%{project_name}%"))
    if contractor_company:
        conditions.append(ToContract.contractor_company.ilike(f"%{contractor_company}%"))
    types = split_values(statement_type)
    if types:
        conditions.append(ToStatement.type.in_([_parse_enum(StatementType, item, "statement_type") for item in types]))
    if gross_min is not None:
        conditions.append(ToIncomeRegistration.gross_amount >= gross_min)
    if gross_max is not None:
        conditions.append(ToIncomeRegistration.gross_amount <= gross_max)
    if net_receivable_min is not None:
        conditions.append(ToIncomeRegistration.net_receivable_amount >= net_receivable_min)
    if net_receivable_max is not None:
        conditions.append(ToIncomeRegistration.net_receivable_amount <= net_receivable_max)
    lower, upper = jalali_bound(date_from, "date_from"), jalali_bound(date_to, "date_to")
    if lower:
        conditions.append(jalali_key(ToIncomeRegistration.letter_date) >= lower)
    if upper:
        conditions.append(jalali_key(ToIncomeRegistration.letter_date) <= upper)
    return conditions


async def _incomes_summary(db: AsyncSession, conditions: list) -> dict:
    """Counts and sums over the ENTIRE filtered income set, also split by the statement type (وضعیت/تعدیل/مابه‌التفاوت)."""
    rows = (
        await db.execute(
            select(
                ToStatement.type,
                ToIncomeRegistration.workflow_status,
                func.count(),
                func.coalesce(func.sum(ToIncomeRegistration.gross_amount), Decimal("0")),
                func.coalesce(func.sum(ToIncomeRegistration.net_receivable_amount), Decimal("0")),
            )
            .select_from(ToIncomeRegistration)
            .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
            .join(ToContract, ToContract.id == ToStatement.contract_id)
            .where(*conditions)
            .group_by(ToStatement.type, ToIncomeRegistration.workflow_status)
        )
    ).all()

    def empty() -> dict:
        return {
            "total_count": 0, "draft_count": 0, "final_count": 0,
            "gross_total": Decimal("0"), "final_gross_total": Decimal("0"),
            "net_receivable_total": Decimal("0"), "final_net_receivable_total": Decimal("0"),
        }

    def add(target: dict, workflow, count: int, gross: Decimal, receivable: Decimal) -> None:
        target["total_count"] += count
        target["gross_total"] += gross
        target["net_receivable_total"] += receivable
        if workflow == IncomeWorkflow.FINAL:
            target["final_count"] += count
            target["final_gross_total"] += gross
            target["final_net_receivable_total"] += receivable
        else:
            target["draft_count"] += count

    summary = empty()
    by_type = {kind: {"type": kind, **empty()} for kind in StatementType}
    for kind, workflow, count, gross, receivable in rows:
        add(summary, workflow, count, gross, receivable)
        add(by_type[kind], workflow, count, gross, receivable)
    summary["by_type"] = [by_type[kind] for kind in StatementType]
    return summary


async def list_incomes(
    db: AsyncSession,
    *,
    order_by: str | None = None,
    order: str | None = None,
    limit: int = 50,
    offset: int = 0,
    with_summary: bool = True,
    **filters,
) -> dict:
    conditions = _income_conditions(**filters)
    query = (
        select(ToIncomeRegistration, ToStatement, ToContract)
        .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
        .join(ToContract, ToContract.id == ToStatement.contract_id)
        .where(*conditions)
        .order_by(*_order_clause(_INCOME_ORDER_FIELDS, order_by, order, "created_at", ToIncomeRegistration.id))
    )
    page = await _page(db, query, limit, offset, lambda row: _income_row(row[0], row[1], row[2]))
    if with_summary:
        page["summary"] = await _incomes_summary(db, conditions)
    return page


def _income_amounts(gross: Decimal, rates: dict, explicit: dict) -> dict:
    """Computed deduction amounts honouring explicit manual overrides, plus the derived totals."""
    computed = compute_income_amounts(
        gross,
        rates["insurance_rate"],
        rates["goodwork_rate"],
        rates["commitment_rate"],
        rates["advance_amount"],
        rates["vat_rate"],
    )
    amounts = {field: explicit.get(field) if explicit.get(field) is not None else computed[field] for _, field in _RATE_AMOUNT_PAIRS}
    advance = rates["advance_amount"]
    amounts["net_paid_amount"] = (
        gross - amounts["insurance_amount"] - amounts["goodwork_amount"] - amounts["commitment_amount"] - advance
    )
    amounts["net_receivable_amount"] = amounts["net_paid_amount"] + amounts["vat_amount"]
    return amounts


async def _statement_cumulative_before(db: AsyncSession, statement: ToStatement) -> Decimal:
    """Sum earlier amounts in this contract, type, and section, regardless of finality."""
    series = await _series_statements(db, statement.contract_id, statement.type, statement.section)
    if all(row.id != statement.id for row in series):
        series = await _series_statements(db, statement.contract_id, statement.type, statement.section, ambiguous=True)
    rows = [row for row in series if row.id != statement.id]
    current_from = _period_sort_key(statement.period_from)
    current_to = _period_sort_key(statement.period_to)
    prior_amounts = []
    for candidate in rows:
        candidate_to = _period_sort_key(candidate.period_to)
        if current_from[0] == 0:
            is_prior = candidate_to[0] == 0 and candidate_to[1] <= current_from[1]
        else:
            # Legacy rows without a valid from-date use their period end, then stable creation order.
            is_prior = candidate_to < current_to or (
                candidate_to == current_to
                and (candidate.created_at, candidate.id) < (statement.created_at, statement.id)
            )
        if is_prior:
            prior_amounts.append(candidate.amount)
    return sum(prior_amounts, Decimal("0"))


async def _refresh_cumulative_snapshots(db: AsyncSession, contract_id: uuid.UUID, statement_type: StatementType, section: StatementSection) -> None:
    """Refresh letter snapshots from earlier statements in one contract/type/section group."""
    statements = await _series_statements(db, contract_id, statement_type, section)
    if section in (None, StatementSection.EXECUTION):
        statements += await _series_statements(db, contract_id, statement_type, section, ambiguous=True)
    if not statements:
        return
    snapshots = {statement.id: await _statement_cumulative_before(db, statement) for statement in statements}
    incomes = (
        await db.execute(
            select(ToIncomeRegistration).where(
                ToIncomeRegistration.statement_id.in_(snapshots.keys())
            )
        )
    ).scalars().all()
    for income in incomes:
        income.cumulative_gross_before = snapshots[income.statement_id]


async def create_income(db: AsyncSession, statement_id: uuid.UUID, payload, user_id: uuid.UUID) -> dict:
    statement = await db.get(ToStatement, statement_id)
    if statement is None:
        raise NotFoundError("Statement not found")
    provided = payload.model_dump()
    rates = {rate_field: provided[rate_field] for rate_field, _ in _RATE_AMOUNT_PAIRS} | {"advance_amount": provided["advance_amount"]}
    explicit = {amount_field: provided.get(amount_field) for _, amount_field in _RATE_AMOUNT_PAIRS}
    amounts = _income_amounts(provided["gross_amount"], rates, explicit)
    cumulative = await _statement_cumulative_before(db, statement)
    letter_no, letter_date = await _assign_letter_identity(
        db, statement, await db.get(ToContract, statement.contract_id), provided["letter_no"], provided["letter_date"]
    )
    income = ToIncomeRegistration(
        statement_id=statement_id,
        letter_no=letter_no,
        letter_date=letter_date,
        gross_amount=provided["gross_amount"],
        cumulative_gross_before=cumulative or Decimal("0"),
        created_by=user_id,
        **rates,
        **amounts,
    )
    db.add(income)
    await db.commit()
    await db.refresh(income)
    return _income_row(income, statement, await db.get(ToContract, statement.contract_id))


async def update_income(db: AsyncSession, income_id: uuid.UUID, payload) -> dict:
    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    changes = payload.model_dump(exclude_unset=True)
    # The form always posts these fields; an empty string means "unchanged" — otherwise an
    # edit would wipe the auto-assigned شماره نامه.
    for identity_field in ("letter_no", "letter_date"):
        if changes.get(identity_field, None) == "":
            del changes[identity_field]
    # A stored amount equal to its computed value is "not overridden": it recomputes when gross/rates move.
    old_computed = compute_income_amounts(
        income.gross_amount, income.insurance_rate, income.goodwork_rate, income.commitment_rate, income.advance_amount, income.vat_rate
    )
    rates = {rate_field: changes.get(rate_field, getattr(income, rate_field)) for rate_field, _ in _RATE_AMOUNT_PAIRS}
    rates["advance_amount"] = changes.get("advance_amount", income.advance_amount)
    gross = changes.get("gross_amount", income.gross_amount)
    explicit: dict = {}
    for _, amount_field in _RATE_AMOUNT_PAIRS:
        if amount_field in changes:
            explicit[amount_field] = changes[amount_field]
        elif Decimal(str(getattr(income, amount_field))) != Decimal(str(old_computed[amount_field])):
            explicit[amount_field] = getattr(income, amount_field)  # manual override survives
    amounts = _income_amounts(gross, rates, explicit)
    for key, value in {**changes, **rates, **amounts}.items():
        setattr(income, key, value)
    statement = await db.get(ToStatement, income.statement_id)
    await db.flush()
    await _refresh_cumulative_snapshots(db, statement.contract_id, statement.type, statement.section)
    await db.commit()
    await db.refresh(income)
    return _income_row(income, statement, await db.get(ToContract, statement.contract_id))


async def delete_income(db: AsyncSession, income_id: uuid.UUID) -> None:
    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    statement = await db.get(ToStatement, income.statement_id)
    attachment_path = income.attachment_path
    await db.delete(income)
    await db.flush()
    await _refresh_cumulative_snapshots(db, statement.contract_id, statement.type, statement.section)
    await db.commit()
    if attachment_path:
        root = Path(get_settings().upload_dir).resolve()
        path = (root / attachment_path).resolve()
        if path.is_relative_to(root):
            await asyncio.to_thread(path.unlink, missing_ok=True)


async def set_workflow_status(db: AsyncSession, income_id: uuid.UUID, status: IncomeWorkflow) -> dict:
    income = await db.get(ToIncomeRegistration, income_id)
    if income is None:
        raise NotFoundError("Income registration not found")
    statement = await db.get(ToStatement, income.statement_id)
    income.workflow_status = status
    await db.flush()
    await _refresh_cumulative_snapshots(db, statement.contract_id, statement.type, statement.section)
    await db.commit()
    await db.refresh(income)
    return _income_row(income, statement, await db.get(ToContract, statement.contract_id))


async def bulk_set_workflow(db: AsyncSession, income_ids: list[uuid.UUID], status: IncomeWorkflow) -> dict:
    """Finalize / un-finalize many income letters at once; unknown ids are reported, not fatal."""
    ids = list(dict.fromkeys(income_ids))
    rows = (
        await db.execute(
            select(ToIncomeRegistration, ToStatement)
            .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
            .where(ToIncomeRegistration.id.in_(ids))
        )
    ).all()
    found = {income.id for income, _ in rows}
    sequences: set[tuple[uuid.UUID, StatementType, StatementSection]] = set()
    for income, statement in rows:
        income.workflow_status = status
        sequences.add((statement.contract_id, statement.type, statement.section))
    await db.flush()
    for contract_id, statement_type, section in sequences:
        await _refresh_cumulative_snapshots(db, contract_id, statement_type, section)
    await db.commit()
    return {"updated": len(found), "missing": [item for item in ids if item not in found]}


async def contract_income_summary(db: AsyncSession, contract_id: uuid.UUID) -> dict:
    contract = await db.get(ToContract, contract_id)
    if contract is None:
        raise NotFoundError("Contract not found")
    summary = {
        "total_count": 0,
        "draft_count": 0,
        "final_count": 0,
        "gross_total": Decimal("0"),
        "net_receivable_total": Decimal("0"),
        "final_net_receivable_total": Decimal("0"),
    }
    rows = (
        await db.execute(
            select(
                ToIncomeRegistration.workflow_status,
                func.count(),
                func.sum(ToIncomeRegistration.gross_amount),
                func.sum(ToIncomeRegistration.net_receivable_amount),
            )
            .join(ToStatement, ToStatement.id == ToIncomeRegistration.statement_id)
            .where(ToStatement.contract_id == contract_id)
            .group_by(ToIncomeRegistration.workflow_status)
        )
    ).all()
    for workflow, count, gross, receivable in rows:
        summary["total_count"] += count or 0
        summary["gross_total"] += gross or Decimal("0")
        summary["net_receivable_total"] += receivable or Decimal("0")
        if workflow == IncomeWorkflow.FINAL:
            summary["final_count"] = count or 0
            summary["final_net_receivable_total"] = receivable or Decimal("0")
        else:
            summary["draft_count"] = count or 0
    return summary


# ---------------------------------------------------------------------- export
async def _iter_all(db: AsyncSession, list_fn, filters: dict) -> list:
    """Collect every matching record page by page (bounded pages, never one unbounded query)."""
    items: list = []
    offset = 0
    while True:
        page = await list_fn(db, limit=_PAGE_SIZE, offset=offset, with_summary=False, **filters)
        items.extend(page["items"])
        if len(page["items"]) < _PAGE_SIZE or offset + _PAGE_SIZE >= page["total"]:
            return items
        offset += _PAGE_SIZE


async def contracts_export_rows(db: AsyncSession, **filters) -> list[list]:
    rows = []
    for index, contract in enumerate(await _iter_all(db, list_contracts, filters), start=1):
        rows.append([
            index,
            contract["project_name"] or "",
            contract["province"] or "",
            contract["discipline"] or "",
            contract["executive_field"] or "",
            contract["contract_no"],
            contract["contract_date"] or "",
            export_module.fmt_amount(contract["amount"]),
            contract["employer"] or "",
            contract["duration_months"] if contract["duration_months"] is not None else "",
            contract["contractor_company"],
            contract["supervisor"] or "",
            contract["plan_code"] or "",
        ])
    return rows


async def statements_export_rows(db: AsyncSession, **filters) -> list[list]:
    rows = []
    for item in await _iter_all(db, list_statements, filters):
        period = item["period_to"] or item["period_from"] or ""
        rows.append([
            item["project_name"] or "",
            item["contract_no"] or "",
            item["type"].value if hasattr(item["type"], "value") else item["type"],
            item["section"].value if hasattr(item["section"], "value") else (item["section"] or ""),
            item["statement_no"],
            period,
            export_module.fmt_amount(item["amount"]),
            "بله" if item["is_final"] else "خیر",
            "بله" if item["contractor_approved"] else "خیر",
            export_module.fmt_datetime(item["contractor_approved_at"]),
            "بله" if item["consultant_approved"] else "خیر",
            export_module.fmt_datetime(item["consultant_approved_at"]),
            "بله" if item["employer_approved"] else "خیر",
            export_module.fmt_datetime(item["employer_approved_at"]),
        ])
    return rows


async def incomes_export_rows(db: AsyncSession, **filters) -> list[list]:
    rows = []
    for item in await _iter_all(db, list_incomes, filters):
        rows.append([
            item["project_name"] or "",
            item["contract_no"] or "",
            item["contractor_company"] or "",
            item["statement_type"].value if item["statement_type"] and hasattr(item["statement_type"], "value") else (item["statement_type"] or ""),
            item["statement_section"].value if item["statement_section"] and hasattr(item["statement_section"], "value") else (item["statement_section"] or ""),
            item["statement_no"] or "",
            item["statement_period_from"] or "",
            item["statement_period_to"] or "",
            item["letter_no"] or "",
            item["letter_date"] or "",
            export_module.fmt_amount(item["gross_amount"]),
            export_module.fmt_amount(item["insurance_rate"]),
            export_module.fmt_amount(item["insurance_amount"]),
            export_module.fmt_amount(item["goodwork_rate"]),
            export_module.fmt_amount(item["goodwork_amount"]),
            export_module.fmt_amount(item["commitment_rate"]),
            export_module.fmt_amount(item["commitment_amount"]),
            export_module.fmt_amount(item["advance_amount"]),
            export_module.fmt_amount(item["net_paid_amount"]),
            export_module.fmt_amount(item["vat_rate"]),
            export_module.fmt_amount(item["vat_amount"]),
            export_module.fmt_amount(item["net_receivable_amount"]),
            export_module.fmt_amount(item["cumulative_gross_before"]),
            export_module.fmt_amount(item["cumulative_gross_before"] + item["gross_amount"]),
            "تأیید نهایی" if item["workflow_status"] == IncomeWorkflow.FINAL else "پیش‌نویس",
        ])
    return rows


async def income_letter_triples(db: AsyncSession, *, limit: int = 100, **filters) -> list[tuple]:
    """(income, statement, contract) of the filtered incomes, oldest first, bounded — for the merged PDF."""
    page = await list_incomes(db, limit=min(limit, 100), offset=0, with_summary=False, **filters)
    triples: list[tuple] = []
    for item in page["items"]:
        income = await db.get(ToIncomeRegistration, item["id"])
        statement = await db.get(ToStatement, income.statement_id)
        contract = await db.get(ToContract, statement.contract_id)
        triples.append((income, statement, contract))
    triples.reverse()  # letters render oldest → newest like the paper file
    return triples


def export_file(format: str, sheet_title: str, columns: list[str], rows: list[list]) -> bytes:
    """Sync file build (the router calls it via asyncio.to_thread)."""
    if format == "xlsx":
        return export_module.build_xlsx(sheet_title, columns, rows)
    return export_module.build_csv(columns, rows)


# ---------------------------------------------------------------------- import
def _similarity(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, " ".join(a.split()), " ".join(b.split())).ratio()


_PROJECT_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PROJECT_STOPWORDS = {
    "احداث", "اجرا", "اجرای", "عملیات", "عملیاتِ", "تکمیل", "بهسازی", "ساخت", "ساختِ",
    "پروژه", "قرارداد", "راه", "راههای", "راههایروستایی", "روستایی", "محور", "مسیر",
    "سازی", "شهرستان", "استان", "واقع", "در", "و", "به", "از", "حدفاصل",
    "محدوده", "خط", "آب", "معدن", "مجتمع", "صنعتی", "فقره", "طرفین", "تونل",
}


def _project_tokens(value: str | None) -> set[str]:
    text = (value or "").translate(_PROJECT_DIGITS).lower()
    text = text.translate(str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه"}))
    text = text.replace("\u200c", " ").replace("ـ", " ")
    text = re.sub(r"سر\s*بیشه", "سربیشه", text)
    text = re.sub(r"گیلان\s*غرب", "گیلانغرب", text)
    text = re.sub(r"کنار\s*تخته", "کنارتخته", text)
    text = re.sub(r"نی\s*ریز", "نیریز", text)
    words = re.findall(r"[0-9a-zآ-ی]+", text)
    number_words = {"یک": "1", "اول": "1", "دو": "2", "دوم": "2", "سه": "3", "سوم": "3", "چهار": "4", "چهارم": "4"}
    return {number_words.get(word, word) for word in words if word not in _PROJECT_STOPWORDS}


def _legacy_project_similarity(aliases: list[str], contract: ToContract) -> float:
    """Match both legacy sheet labels and A1 descriptions against technical-office contracts."""
    candidate_names = [name for name in (contract.project_name, contract.name) if name]
    if not candidate_names:
        return 0.0
    # Prefer the alias carrying more project-specific words. Otherwise a generic A1
    # like «خرامه نیریز» can override the more precise sheet name «خرامه نیریز - قطعه دو».
    token_counts = {alias: len(_project_tokens(alias)) for alias in aliases}
    max_token_count = max(token_counts.values(), default=0)
    specific_aliases = [alias for alias in aliases if token_counts[alias] == max_token_count]
    score = 0.0
    alias_numbers = {
        number for alias in specific_aliases
        for number in re.findall(r"(?<!\d)\d{4,}(?!\d)", alias.translate(_PROJECT_DIGITS))
    }
    contract_digits = re.sub(r"\D", "", (contract.contract_no or "").translate(_PROJECT_DIGITS))
    if any(number in contract_digits for number in alias_numbers):
        score = 1.0
    for alias in specific_aliases:
        normalized_alias = "".join(sorted(_project_tokens(alias)))
        alias_tokens = _project_tokens(alias)
        for name in candidate_names:
            normalized_name = "".join(sorted(_project_tokens(name)))
            name_tokens = _project_tokens(name)
            if normalized_alias and normalized_name and (
                normalized_alias in normalized_name or normalized_name in normalized_alias
            ):
                score = max(score, 0.98)
            if alias_tokens:
                coverage = len(alias_tokens & name_tokens) / len(alias_tokens)
                score = max(score, coverage * 0.96)
                score = max(score, SequenceMatcher(None, normalized_alias, normalized_name).ratio())
    return score


async def _match_project_text(db: AsyncSession, project_name: str | None) -> dict | None:
    """Best fuzzy text match of «نام پروژه» against Orbit projects and existing contract names.

    Text-only and informational: it links an existing project when confident (≥0.90);
    0.75–0.90 is reported as suspicious for manual confirmation; below that there is no match.
    """
    if not project_name or not project_name.strip():
        return None
    candidates = [(name, pid) for name, pid in (await db.execute(select(Project.name, Project.id))).all()]
    existing = (await db.execute(select(ToContract.project_name).where(ToContract.project_name.is_not(None)))).scalars()
    candidates.extend((name, None) for name in existing)
    best_text, best_id, best_ratio = None, None, 0.0
    for text, pid in candidates:
        ratio = _similarity(project_name, text)
        if ratio > best_ratio:
            best_text, best_id, best_ratio = text, pid, ratio
    if best_ratio < _IMPORT_MATCH_SUSPICIOUS:
        return {"matched_project_id": None, "matched_project_name": None, "similarity": round(best_ratio, 3), "confidence": "unsure"}
    return {
        "matched_project_id": best_id,  # suggestion; applied automatically only when confident
        "matched_project_name": best_text,
        "similarity": round(best_ratio, 3),
        "confidence": "confident" if best_ratio >= _IMPORT_MATCH_CONFIDENT else "suspicious",
    }


async def import_contracts(db: AsyncSession, data: bytes, filename: str | None, *, dry_run: bool, user_id: uuid.UUID) -> dict:
    parsed = parse_contracts_csv(data, filename)
    errors = list(parsed.errors)
    existing_keys = {
        (no, company)
        for no, company in (await db.execute(select(ToContract.contract_no, ToContract.contractor_company))).all()
    }
    project_matches, new_rows = [], []
    seen_in_file: set[tuple[str, str]] = set()
    duplicates = 0
    for row in parsed.rows:
        if not row.contract_no or not row.contractor_company:
            errors.append({"row": row.row, "error": "missing contract number or contractor company"})
            continue
        key = (row.contract_no, row.contractor_company)
        if key in existing_keys or key in seen_in_file:
            duplicates += 1
            continue
        seen_in_file.add(key)
        match = await _match_project_text(db, row.project_name)
        if match is not None:
            project_matches.append({"row": row.row, "project_name": row.project_name, **match})
        new_rows.append((row, match))
    if not dry_run:
        for row, match in new_rows:
            confident = match is not None and match["confidence"] == "confident"
            db.add(
                ToContract(
                    project_id=match["matched_project_id"] if confident else None,
                    project_name=row.project_name,
                    province=row.province,
                    discipline=row.discipline,
                    executive_field=row.executive_field,
                    contract_no=row.contract_no,
                    contract_date=row.contract_date,
                    amount=row.amount,
                    employer=row.employer,
                    duration_months=row.duration_months,
                    contractor_company=row.contractor_company,
                    supervisor=row.supervisor,
                    plan_code=row.plan_code,
                    created_by=user_id,
                )
            )
        await db.commit()
    return {
        "dry_run": dry_run,
        "new_count": len(new_rows),
        "duplicate_count": duplicates,
        "error_count": len(errors),
        "errors": errors,
        "project_matches": project_matches,
    }


async def import_statements(db: AsyncSession, data: bytes, filename: str | None, *, dry_run: bool, user_id: uuid.UUID) -> dict:
    parsed = parse_statements_csv(data, filename)
    errors = list(parsed.errors)
    all_contracts = (await db.execute(select(ToContract))).scalars().all()
    contracts_by_no: dict[str, list[ToContract]] = {}
    for contract in all_contracts:
        contracts_by_no.setdefault(contract.contract_no, []).append(contract)
    company_candidates = [(c.project_name or c.name or "", c.contractor_company) for c in all_contracts if c.project_name or c.name]
    # A file row without «بخش» can't be told apart by number alone, so the amount joins its identity.
    existing_statement_keys: set[tuple] = set()  # (contract, type, section, no)
    existing_amount_keys: set[tuple] = set()  # (contract, type, no, amount), any section
    existing_blank_keys: set[tuple] = set()  # same, only statements stored without a section
    existing_period_keys: set[tuple] = set()  # (contract, type, amount, period_to): survives a renumbering in the app
    for cid, t, section, no, amount, period_to in (
        await db.execute(select(
            ToStatement.contract_id, ToStatement.type, ToStatement.section, ToStatement.statement_no,
            ToStatement.amount, ToStatement.period_to,
        ))
    ).all():
        type_value = t.value if hasattr(t, "value") else str(t)
        existing_statement_keys.add((cid, type_value, section, no))
        existing_amount_keys.add((cid, type_value, no, amount))
        if period_to:
            existing_period_keys.add((cid, type_value, amount, period_to))
        if section is None:
            existing_blank_keys.add((cid, type_value, no, amount))

    statement_counts = dict((await db.execute(
        select(ToStatement.contract_id, func.count(ToStatement.id)).group_by(ToStatement.contract_id)
    )).all())

    project_matches, new_rows = [], []
    seen_in_file: set[tuple] = set()
    duplicates = 0
    for row in parsed.rows:
        if row.contract_no:
            candidates = contracts_by_no.get(row.contract_no, [])
        else:
            # Legacy project-per-sheet workbooks do not carry a contract number. Resolve
            # against existing technical-office contracts by project name, never by creating
            # an implicit contract with a fabricated number.
            aliases = row.project_aliases or ([row.project_name] if row.project_name else [])
            explicit_numbers = [
                number.translate(_PROJECT_DIGITS)
                for alias in aliases
                for number in re.findall(r"قرارداد\s*([0-9۰-۹]{4,})", alias)
            ]
            exact_number_matches = [
                c for c in all_contracts
                if any(number in re.sub(r"\D", "", (c.contract_no or "").translate(_PROJECT_DIGITS))
                       for number in explicit_numbers)
            ]
            if exact_number_matches:
                candidates = exact_number_matches
                best_ratio = 1.0
                close = exact_number_matches
            else:
                ranked = sorted(
                    ((_legacy_project_similarity(aliases, c), c) for c in all_contracts),
                    key=lambda item: item[0], reverse=True,
                )
                best_ratio = ranked[0][0] if ranked else 0.0
                close = [contract for ratio, contract in ranked if best_ratio - ratio < 0.015]
                candidates = []
                if best_ratio >= _IMPORT_MATCH_CONFIDENT and len(close) > 1:
                    populated = [c for c in close if statement_counts.get(c.id, 0) > 0]
                    if len(populated) == 1:
                        close = populated
            if best_ratio >= _IMPORT_MATCH_CONFIDENT and len(close) == 1:
                candidates = [close[0]]
            else:
                errors.append({
                    "row": row.row,
                    "project_name": row.project_name,
                    "project_aliases": aliases,
                    "error": "project name did not identify one existing contract confidently",
                    "best_similarity": round(best_ratio, 3),
                    "candidate_contracts": [
                        {"contract_no": c.contract_no, "project_name": c.project_name or c.name}
                        for c in close[:5]
                    ],
                })
                continue
        if len(candidates) > 1:
            # Same number at several companies: pick the contract whose project name matches best.
            candidates = sorted(candidates, key=lambda c: _similarity(row.project_name, c.project_name or c.name), reverse=True)
        contract = candidates[0] if candidates else None
        created = None
        if contract is None:
            # Implicit contract: infer the company from the closest project name, else the placeholder.
            company = _UNKNOWN_COMPANY
            best_company, best_ratio = None, 0.0
            for name, contractor in company_candidates:
                ratio = _similarity(row.project_name, name)
                if ratio > best_ratio:
                    best_company, best_ratio = contractor, ratio
            if best_company and best_ratio >= _IMPORT_MATCH_CONFIDENT:
                company = best_company
            created = {"contract_no": row.contract_no, "project_name": row.project_name, "contractor_company": company}
            match = await _match_project_text(db, row.project_name)
            if match is not None:
                project_matches.append({"row": row.row, "project_name": row.project_name, **match})
        number = row.statement_no or ""
        statement_key = (contract.id if contract is not None else row.contract_no or row.project_name,
                         row.type, row.section, number, row.amount if row.section is None else None)
        if statement_key in seen_in_file:
            duplicates += 1
            continue
        if contract is not None:
            amount_key = (contract.id, str(row.type), number, row.amount)
            if row.section is None:
                exists = amount_key in existing_amount_keys or (contract.id, str(row.type), row.amount, row.period_to) in existing_period_keys
            else:
                exists = (contract.id, str(row.type), row.section, number) in existing_statement_keys or amount_key in existing_blank_keys
            if exists:
                duplicates += 1
                continue
        seen_in_file.add(statement_key)
        new_rows.append((row, contract, created))
    # A number repeated with different amounts and no section means several unnamed series are mixed:
    # their «از تاریخ» can't be derived, so it stays empty.
    blank_amounts: dict[tuple, set] = {}
    for row in parsed.rows:
        if row.section is None:
            blank_amounts.setdefault((row.contract_no, row.type, row.statement_no), set()).add(row.amount)
    mixed_series = {(contract_no, type_) for (contract_no, type_, _no), amounts in blank_amounts.items() if len(amounts) > 1}
    if not dry_run:
        created_cache: dict[tuple[str, str], ToContract] = {}
        # «از تاریخ» chain per (contract, type): a row's from = the تا-تاریخ of the latest
        # same-type statement before it (DB rows and rows staged earlier in this file alike).
        chain: dict[tuple[uuid.UUID, str, str | None], tuple[tuple[int, str], str]] = {}
        touched: set[tuple] = set()
        for row, contract, created in new_rows:
            if contract is None:
                cache_key = (created["contract_no"], created["contractor_company"])
                contract = created_cache.get(cache_key)
                if contract is None:
                    confident = await _match_project_text(db, created["project_name"])
                    contract = ToContract(
                        project_id=confident["matched_project_id"] if confident and confident["confidence"] == "confident" else None,
                        project_name=created["project_name"],
                        contract_no=created["contract_no"],
                        contractor_company=created["contractor_company"],
                        created_by=user_id,
                    )
                    db.add(contract)
                    await db.flush()
                    created_cache[cache_key] = contract
            period_from = row.period_from
            section = StatementSection(row.section) if row.section else None
            mixed = section is None and (row.contract_no, row.type) in mixed_series
            if not period_from and not mixed and _valid_jalali(row.period_to):
                identity = (contract.id, str(row.type), row.section)
                if identity not in chain:
                    latest = await _derive_period_from(db, contract.id, StatementType(row.type), section)
                    if not latest:
                        # First statement of this type: the chain starts at the contract date.
                        latest = contract.contract_date if _valid_jalali(contract.contract_date) else None
                    chain[identity] = (_period_sort_key(latest), latest) if latest else (None, None)
                previous_key, previous_to = chain[identity]
                period_from = previous_to
                row_key = _period_sort_key(row.period_to)
                if previous_key is None or row_key > previous_key:
                    chain[identity] = (row_key, row.period_to)
            touched.add((contract.id, StatementType(row.type), section))
            db.add(
                ToStatement(
                    contract_id=contract.id,
                    type=StatementType(row.type),
                    section=section,
                    statement_no=row.statement_no or "",
                    period_from=period_from,
                    period_to=row.period_to,
                    amount=row.amount,
                    is_final=row.is_final,
                    contractor_approved=row.contractor_approved,
                    contractor_approved_at=row.contractor_approved_at,
                    consultant_approved=row.consultant_approved,
                    consultant_approved_at=row.consultant_approved_at,
                    employer_approved=row.employer_approved,
                    employer_approved_at=row.employer_approved_at,
                )
            )
        await db.flush()
        for contract_id, statement_type, section in touched:
            await _refresh_cumulative_snapshots(db, contract_id, statement_type, section)
        await db.commit()
    return {
        "dry_run": dry_run,
        "new_count": len(new_rows),
        "duplicate_count": duplicates,
        "error_count": len(errors),
        "errors": errors,
        "project_matches": project_matches,
    }


# ---------------------------------------------------------------- income import
async def import_incomes(db: AsyncSession, data: bytes, filename: str | None, *, dry_run: bool, user_id: uuid.UUID) -> dict:
    """Import income letters and attach each row to an existing statement.

    Matching is by the statement identity «پروژه + نوع + شماره»: candidate statements with
    the same type/statement_no are ranked by project-name similarity against their contract;
    below the confident threshold the row errors instead of guessing. Rows never create
    statements or contracts. `cumulative_gross_before` comes from earlier same-type statement
    amounts and does not depend on income finality or import order.
    """
    parsed = parse_incomes_csv(data, filename)
    errors = list(parsed.errors)
    contracts = (await db.execute(select(ToContract))).scalars().all()
    statements = (await db.execute(select(ToStatement))).scalars().all()
    contracts_by_id = {c.id: c for c in contracts}
    candidates_by_identity: dict[tuple[str, str], list[ToStatement]] = {}
    for statement in statements:
        candidates_by_identity.setdefault((str(statement.type.value), statement.statement_no), []).append(statement)
    # Duplicate = same statement + same gross + same letter date (letter numbers are auto-assigned,
    # so they cannot participate in identity).
    existing_keys = {
        (str(sid), str(Decimal(str(gross)).normalize()), letter_date or "")
        for sid, gross, letter_date, letter_no in (
            await db.execute(
                select(
                    ToIncomeRegistration.statement_id,
                    ToIncomeRegistration.gross_amount,
                    ToIncomeRegistration.letter_date,
                    ToIncomeRegistration.letter_no,
                )
            )
        ).all()
    }

    project_matches, new_rows = [], []
    seen_in_file: set[tuple[str, str, str, str]] = set()
    duplicates = 0
    for row in parsed.rows:
        identity = (str(row.type), row.statement_no or "")
        candidates = candidates_by_identity.get(identity, [])
        if row.contract_no:
            candidates = [s for s in candidates if contracts_by_id[s.contract_id].contract_no == row.contract_no] or candidates
        if row.section:
            candidates = [s for s in candidates if s.section == row.section]
        if not row.section and len({s.section for s in candidates}) > 1:
            errors.append({"row": row.row, "error": "section is required because this statement number exists in multiple sections"})
            continue
        if not row.section and len(candidates) > len({s.contract_id for s in candidates}):
            errors.append({"row": row.row, "error": "several statements without a section share this number; assign their sections first"})
            continue
        best_statement, best_ratio = None, 0.0
        for statement in candidates:
            contract = contracts_by_id[statement.contract_id]
            ratio = _similarity(row.project_name, contract.project_name or contract.name or contract.contract_no)
            if ratio > best_ratio:
                best_statement, best_ratio = statement, ratio
        if row.project_name:
            match = await _match_project_text(db, row.project_name)
            if match is not None and match["confidence"] != "unsure":
                project_matches.append({"row": row.row, "project_name": row.project_name, **match})
        if best_statement is None or best_ratio < _IMPORT_MATCH_CONFIDENT:
            errors.append({
                "row": row.row,
                "error": (
                    "statement not found: no confident match for "
                    f"«{row.project_name or '—'} / {row.type} / {row.statement_no}»"
                    + (f" (closest similarity {best_ratio:.2f})" if best_statement is not None else "")
                ),
            })
            continue
        key = (str(best_statement.id), str(row.gross.normalize()), row.letter_date or "")
        if key in seen_in_file or key in existing_keys:
            duplicates += 1
            continue
        seen_in_file.add(key)
        new_rows.append((row, best_statement))
    if not dry_run and new_rows:
        staged_seq: dict = {}
        contracts_by_id_import = {
            c.id: c
            for c in (await db.execute(select(ToContract).where(ToContract.id.in_({s.contract_id for _, s in new_rows})))).scalars()
        }
        for row, statement in new_rows:
            snapshot = await _statement_cumulative_before(db, statement)
            letter_no, letter_date = await _assign_letter_identity(
                db, statement, contracts_by_id_import[statement.contract_id], row.letter_no, row.letter_date, staged_seq
            )
            db.add(
                ToIncomeRegistration(
                    statement_id=statement.id,
                    letter_no=letter_no,
                    letter_date=letter_date,
                    gross_amount=row.gross,
                    cumulative_gross_before=snapshot,
                    workflow_status=IncomeWorkflow.FINAL if row.is_final else IncomeWorkflow.DRAFT,
                    created_by=user_id,
                    insurance_rate=Decimal("1.6"),
                    goodwork_rate=Decimal("10"),
                    commitment_rate=Decimal("0"),
                    advance_amount=Decimal("0"),
                    vat_rate=Decimal("10"),
                    **_income_amounts(
                        row.gross,
                        {
                            "insurance_rate": Decimal("1.6"),
                            "goodwork_rate": Decimal("10"),
                            "commitment_rate": Decimal("0"),
                            "advance_amount": Decimal("0"),
                            "vat_rate": Decimal("10"),
                        },
                        {},
                    ),
                )
            )
        await db.commit()
    return {
        "dry_run": dry_run,
        "new_count": len(new_rows),
        "duplicate_count": duplicates,
        "error_count": len(errors),
        "errors": errors,
        "project_matches": project_matches,
    }
