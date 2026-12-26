"""Query-string filter objects and SQL helpers shared by the list, summary and export endpoints.

Each `*Filters` class is a FastAPI dependency: the same object feeds the table list, its totals and the file
exports, so what a user filters on screen is exactly what they export. Every sort key is whitelisted in the
service (never raw input).
"""

import re
import uuid
from decimal import Decimal

from sqlalchemy import Numeric, cast, func

from app.core.exceptions import BadRequestError

_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_JALALI_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")


def jalali_key(column):
    """SQL expression turning a stored shamsi string (`1404/2/5`) into a sortable `1404/02/05`."""
    return func.concat(
        func.split_part(column, "/", 1),
        "/",
        func.lpad(func.split_part(column, "/", 2), 2, "0"),
        "/",
        func.lpad(func.split_part(column, "/", 3), 2, "0"),
    )


def number_key(column):
    """SQL expression for the first number in a free-text column (Persian digits accepted), so 2 sorts before 10."""
    ascii_digits = func.translate(column, "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return cast(func.substring(ascii_digits, "[0-9]+"), Numeric)


def jalali_bound(value: str | None, field_name: str) -> str | None:
    """Validate + zero-pad a shamsi filter bound; Persian digits are accepted."""
    if not value:
        return None
    match = _JALALI_RE.match(value.strip().translate(_PERSIAN_DIGITS))
    if not match:
        raise BadRequestError(f"invalid {field_name}: expected YYYY/MM/DD")
    year, month, day = match.groups()
    return f"{year}/{int(month):02d}/{int(day):02d}"


def split_values(value: str | None) -> list[str]:
    """`a,b,c` → ['a', 'b', 'c'] (multi-select filters travel as one comma-separated parameter)."""
    return [part.strip() for part in value.split(",") if part.strip()] if value else []


class ContractFilters:
    def __init__(
        self,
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
        order_by: str | None = None,
        order: str | None = None,
    ):
        self.q = q
        self.project_id = project_id
        self.province = province
        self.employer = employer
        self.contractor_company = contractor_company
        self.discipline = discipline
        self.executive_field = executive_field
        self.supervisor = supervisor
        self.status = status
        self.amount_min = amount_min
        self.amount_max = amount_max
        self.date_from = date_from
        self.date_to = date_to
        self.order_by = order_by
        self.order = order

    def as_kwargs(self) -> dict:
        return dict(vars(self))


class StatementFilters:
    """Column filters of the statements page/exports — union of the substring/flag dialect and the
    ranged/bucketed dialect (period range, amount range, approval buckets), plus multi type/section."""

    def __init__(
        self,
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
        order_by: str | None = None,
        order: str | None = None,
    ):
        self.contract_id = contract_id
        self.type = type
        self.section = section
        self.is_final = is_final
        self.q = q
        self.statement_no = statement_no
        self.period = period
        self.amount = amount
        self.contractor_approved = contractor_approved
        self.consultant_approved = consultant_approved
        self.employer_approved = employer_approved
        self.project = project
        self.contract_no = contract_no
        self.company = company
        self.project_name = project_name
        self.contractor_company = contractor_company
        self.approval = approval
        self.amount_min = amount_min
        self.amount_max = amount_max
        self.period_from = period_from
        self.period_to = period_to
        self.order_by = order_by
        self.order = order

    def as_kwargs(self) -> dict:
        return dict(vars(self))


class IncomeFilters:
    def __init__(
        self,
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
        order_by: str | None = None,
        order: str | None = None,
    ):
        self.statement_id = statement_id
        self.contract_id = contract_id
        self.workflow_status = workflow_status
        self.q = q
        self.letter_no = letter_no
        self.contract_no = contract_no
        self.project_name = project_name
        self.contractor_company = contractor_company
        self.statement_type = statement_type
        self.gross_min = gross_min
        self.gross_max = gross_max
        self.net_receivable_min = net_receivable_min
        self.net_receivable_max = net_receivable_max
        self.date_from = date_from
        self.date_to = date_to
        self.order_by = order_by
        self.order = order

    def as_kwargs(self) -> dict:
        return dict(vars(self))
