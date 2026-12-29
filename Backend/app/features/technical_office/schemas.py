"""Pydantic schemas of the technical-office module.

Write schemas carry only caller-provided fields; deduction amounts of an income
registration are computed in `service.py` (explicit amounts are manual overrides).
Read schemas serialize Decimals as strings (repo-wide convention for money).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .models import ContractStatus, IncomeWorkflow, StatementSection, StatementType


# ---------------------------------------------------------------- contracts
class ContractCreate(BaseModel):
    contract_no: str
    contractor_company: str
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    name: str | None = None
    province: str | None = None
    discipline: str | None = None
    executive_field: str | None = None
    contract_date: str | None = None
    amount: Decimal | None = None
    employer: str | None = None
    duration_months: int | None = None
    supervisor: str | None = None
    plan_code: str | None = None
    status: ContractStatus = ContractStatus.ACTIVE


class ContractUpdate(BaseModel):
    contract_no: str | None = None
    contractor_company: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    name: str | None = None
    province: str | None = None
    discipline: str | None = None
    executive_field: str | None = None
    contract_date: str | None = None
    amount: Decimal | None = None
    employer: str | None = None
    duration_months: int | None = None
    supervisor: str | None = None
    plan_code: str | None = None
    status: ContractStatus | None = None


class ContractRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_no: str
    contractor_company: str
    display_name: str
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    name: str | None = None
    province: str | None = None
    discipline: str | None = None
    executive_field: str | None = None
    contract_date: str | None = None
    amount: Decimal | None = None
    employer: str | None = None
    duration_months: int | None = None
    supervisor: str | None = None
    plan_code: str | None = None
    status: ContractStatus
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ContractDetail(ContractRead):
    """Single contract plus roll-up stats over its final statements/incomes."""
    statement_count: int = 0
    final_gross_total: Decimal = Decimal("0")
    final_net_total: Decimal = Decimal("0")


class ContractsSummary(BaseModel):
    """Aggregates over the entire filtered contract set — independent of limit/offset."""
    total_count: int = 0
    active_count: int = 0
    closed_count: int = 0
    cancelled_count: int = 0
    amount_total: Decimal = Decimal("0")


class ContractPage(BaseModel):
    items: list[ContractRead]
    total: int
    summary: ContractsSummary | None = None


class ContractFacets(BaseModel):
    """Distinct values present in the data — feeds the filter dropdowns."""
    provinces: list[str] = Field(default_factory=list)
    employers: list[str] = Field(default_factory=list)
    contractor_companies: list[str] = Field(default_factory=list)
    disciplines: list[str] = Field(default_factory=list)
    executive_fields: list[str] = Field(default_factory=list)
    supervisors: list[str] = Field(default_factory=list)


# --------------------------------------------------------------- statements
class StatementCreate(BaseModel):
    type: StatementType
    section: StatementSection | None = StatementSection.EXECUTION
    statement_no: str
    amount: Decimal
    period_from: str | None = None
    period_to: str | None = None
    is_final: bool = False
    contractor_approved: bool = False
    contractor_approved_at: datetime | None = None
    consultant_approved: bool = False
    consultant_approved_at: datetime | None = None
    employer_approved: bool = False
    employer_approved_at: datetime | None = None


class StatementUpdate(BaseModel):
    type: StatementType | None = None
    section: StatementSection | None = None
    statement_no: str | None = None
    amount: Decimal | None = None
    period_from: str | None = None
    period_to: str | None = None
    is_final: bool | None = None
    contractor_approved: bool | None = None
    contractor_approved_at: datetime | None = None
    consultant_approved: bool | None = None
    consultant_approved_at: datetime | None = None
    employer_approved: bool | None = None
    employer_approved_at: datetime | None = None


class StatementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    type: StatementType
    section: StatementSection | None
    statement_no: str
    period_from: str | None = None
    period_to: str | None = None
    amount: Decimal
    is_final: bool
    contractor_approved: bool
    contractor_approved_at: datetime | None = None
    consultant_approved: bool
    consultant_approved_at: datetime | None = None
    employer_approved: bool
    employer_approved_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Parent info, filled only by the global list endpoint (drill-down navigation).
    contract_no: str | None = None
    contract_display_name: str | None = None
    contractor_company: str | None = None
    project_name: str | None = None


class StatementTypeTotal(BaseModel):
    """Per-type roll-up shown at the bottom of the statements page."""
    type: StatementType
    count: int = 0
    amount: Decimal = Decimal("0")
    final_count: int = 0
    final_amount: Decimal = Decimal("0")


class StatementsSummary(BaseModel):
    """Aggregates over the entire filtered statement set — independent of limit/offset."""
    total_count: int = 0
    total_amount: Decimal = Decimal("0")
    final_count: int = 0
    final_amount: Decimal = Decimal("0")
    non_final_count: int = 0
    non_final_amount: Decimal = Decimal("0")
    by_type: list[StatementTypeTotal] = Field(default_factory=list)


class StatementPage(BaseModel):
    items: list[StatementRead]
    total: int
    summary: StatementsSummary | None = None


class StatementGroupRead(BaseModel):
    """One contract row of the grouped statements view, with its matching statements nested."""
    model_config = ConfigDict(from_attributes=True)

    contract: ContractRead
    statement_count: int = 0
    statements_amount: Decimal = Decimal("0")
    statements: list[StatementRead] = Field(default_factory=list)


class StatementGroupPage(BaseModel):
    items: list[StatementGroupRead]
    total: int  # contracts, not statements — pagination runs on contract rows
    summary: StatementsSummary


# ------------------------------------------------------------------ incomes
class IncomeCreate(BaseModel):
    gross_amount: Decimal
    letter_no: str | None = None
    letter_date: str | None = None
    insurance_rate: Decimal = Decimal("1.6")
    insurance_amount: Decimal | None = None
    goodwork_rate: Decimal = Decimal("10")
    goodwork_amount: Decimal | None = None
    commitment_rate: Decimal = Decimal("0")
    commitment_amount: Decimal | None = None
    advance_amount: Decimal = Decimal("0")
    vat_rate: Decimal = Decimal("10")
    vat_amount: Decimal | None = None


class IncomeUpdate(BaseModel):
    gross_amount: Decimal | None = None
    letter_no: str | None = None
    letter_date: str | None = None
    insurance_rate: Decimal | None = None
    insurance_amount: Decimal | None = None
    goodwork_rate: Decimal | None = None
    goodwork_amount: Decimal | None = None
    commitment_rate: Decimal | None = None
    commitment_amount: Decimal | None = None
    advance_amount: Decimal | None = None
    vat_rate: Decimal | None = None
    vat_amount: Decimal | None = None


class IncomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    statement_id: uuid.UUID
    letter_no: str | None = None
    letter_date: str | None = None
    gross_amount: Decimal
    insurance_rate: Decimal
    insurance_amount: Decimal
    goodwork_rate: Decimal
    goodwork_amount: Decimal
    commitment_rate: Decimal
    commitment_amount: Decimal
    advance_amount: Decimal
    net_paid_amount: Decimal
    vat_rate: Decimal
    vat_amount: Decimal
    net_receivable_amount: Decimal
    cumulative_gross_before: Decimal
    workflow_status: IncomeWorkflow
    attachment_name: str | None = None
    attachment_content_type: str | None = None
    attachment_size: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Parent info, filled only by the global list endpoint.
    statement_type: StatementType | None = None
    statement_section: StatementSection | None = None
    statement_no: str | None = None
    statement_period_from: str | None = None
    statement_period_to: str | None = None
    contract_id: uuid.UUID | None = None
    contract_no: str | None = None
    contract_display_name: str | None = None
    contractor_company: str | None = None
    project_name: str | None = None


class IncomeSummary(BaseModel):
    """Roll-up of income registrations, split by workflow status (and, on the global list, by statement type)."""
    total_count: int = 0
    draft_count: int = 0
    final_count: int = 0
    gross_total: Decimal = Decimal("0")
    final_gross_total: Decimal = Decimal("0")
    net_receivable_total: Decimal = Decimal("0")
    final_net_receivable_total: Decimal = Decimal("0")
    by_type: list["IncomeTypeSummary"] = Field(default_factory=list)


class IncomeTypeSummary(BaseModel):
    """The same totals for one statement type."""
    type: StatementType
    total_count: int = 0
    draft_count: int = 0
    final_count: int = 0
    gross_total: Decimal = Decimal("0")
    final_gross_total: Decimal = Decimal("0")
    net_receivable_total: Decimal = Decimal("0")
    final_net_receivable_total: Decimal = Decimal("0")


IncomeSummary.model_rebuild()


class IncomePage(BaseModel):
    items: list[IncomeRead]
    total: int
    summary: IncomeSummary | None = None


class BulkWorkflowRequest(BaseModel):
    income_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    action: Literal["finalize", "unfinalize"]


class BulkWorkflowResult(BaseModel):
    updated: int
    missing: list[uuid.UUID] = Field(default_factory=list)


# ------------------------------------------------------------ import/export
class ProjectMatch(BaseModel):
    """Fuzzy text match of an imported «نام پروژه» against Orbit projects (informational only)."""
    row: int
    project_name: str
    matched_project_id: uuid.UUID | None = None
    matched_project_name: str | None = None
    similarity: float
    confidence: str  # confident | suspicious | unsure


class ImportReport(BaseModel):
    dry_run: bool
    new_count: int = 0
    duplicate_count: int = 0
    error_count: int = 0
    errors: list[dict] = Field(default_factory=list)
    project_matches: list[ProjectMatch] = Field(default_factory=list)
