"""Data-lab tables (`lab_*`). Independent from the volume report: nothing here writes to `vr_*`.

Layers: files -> sheets (with the raw cell grid) -> blocks (the coverage ledger) -> facts. Every fact keeps its sheet,
row and columns, so any number on screen can be followed back to the cells it came from. Facts are derived data:
reprocessing a file deletes and rebuilds them.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _fk(target: str, ondelete: str, nullable: bool = False) -> Mapped:
    return mapped_column(ForeignKey(f"{target}.id", ondelete=ondelete), nullable=nullable, index=True)


def _amount() -> Mapped[Decimal | None]:
    return mapped_column(Numeric(28, 4))


def _ratio() -> Mapped[Decimal | None]:
    return mapped_column(Numeric(28, 8))


class LabCompany(Base):
    __tablename__ = "lab_companies"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_norm: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    aliases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    created_at: Mapped[datetime] = _now()


class LabProject(Base):
    """A workshop / project as named on the sheets (merging different spellings is a later, manual step)."""

    __tablename__ = "lab_projects"
    __table_args__ = (UniqueConstraint("company_id", "name_norm", name="uq_lab_projects_company_name"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "CASCADE", nullable=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    name_norm: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = _now()


class LabFile(Base):
    __tablename__ = "lab_files"

    id: Mapped[uuid.UUID] = _uuid_pk()
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # upload | volume_report
    vr_report_file_id: Mapped[uuid.UUID | None] = _fk("vr_report_files", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    # `*_locked` = set by a person (or the volume report it came from); detection must not overwrite it.
    company_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date, index=True)
    period_end: Mapped[date | None] = mapped_column(Date)
    period_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fallback_start: Mapped[date | None] = mapped_column(Date)  # the report period, used when titles name none
    fallback_end: Mapped[date | None] = mapped_column(Date)
    basis: Mapped[str] = mapped_column(String(10), default="actual", nullable=False)  # actual | planned
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)  # queued|processing|ready|failed
    error: Mapped[str | None] = mapped_column(Text)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    extractor_version: Mapped[str | None] = mapped_column(String(20))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now()
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LabSheet(Base):
    __tablename__ = "lab_sheets"
    __table_args__ = (UniqueConstraint("file_id", "sheet_index", name="uq_lab_sheets_file_index"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_index: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    visibility: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # expense|income|evm|reference|cumulative|other|empty
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # extracted|ignored|unknown|failed
    reason: Mapped[str | None] = mapped_column(Text)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)
    basis: Mapped[str] = mapped_column(String(10), default="actual", nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # xlsx|xls|pdf-table|pdf-text
    n_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    n_cols: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    grid: Mapped[list] = mapped_column(JSONB, default=list, nullable=False, deferred=True)
    hidden_rows: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    coverage: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    reconciliation: Mapped[dict | None] = mapped_column(JSONB)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    warnings: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)


class LabBlock(Base):
    __tablename__ = "lab_blocks"

    id: Mapped[uuid.UUID] = _uuid_pk()
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # extracted|ignored|unknown|failed
    r0: Mapped[int] = mapped_column(Integer, nullable=False)
    c0: Mapped[int] = mapped_column(Integer, nullable=False)
    r1: Mapped[int] = mapped_column(Integer, nullable=False)
    c1: Mapped[int] = mapped_column(Integer, nullable=False)
    fingerprint: Mapped[str | None] = mapped_column(String(20), index=True)
    note: Mapped[str | None] = mapped_column(String(500))
    check_status: Mapped[str] = mapped_column(String(20), default="none", nullable=False)  # reconciled|mismatch|no_total|none
    declared_total: Mapped[Decimal | None] = _amount()
    computed_total: Mapped[Decimal | None] = _amount()


class _Fact:
    """Columns every extracted record shares (lineage + the dimensions it is grouped by)."""

    id: Mapped[uuid.UUID] = _uuid_pk()
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)  # 0-based row in the sheet grid
    col_from: Mapped[int] = mapped_column(Integer, nullable=False)
    col_to: Mapped[int] = mapped_column(Integer, nullable=False)
    basis: Mapped[str] = mapped_column(String(10), nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    flags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)


def _fact_table(name: str, *extra):
    """`__table_args__` + the foreign keys of a fact table (declared per class: mixins cannot share FK objects)."""
    return (Index(f"ix_{name}_project_period", "project_id", "period_start"), *extra)


class LabMachineUsage(_Fact, Base):
    __tablename__ = "lab_machine_usage"
    __table_args__ = _fact_table("lab_machine_usage")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    name: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    code: Mapped[str | None] = mapped_column(String(100))
    family: Mapped[str] = mapped_column(String(30), nullable=False)
    active: Mapped[Decimal | None] = _amount()
    ready: Mapped[Decimal | None] = _amount()
    broken: Mapped[Decimal | None] = _amount()
    no_driver: Mapped[Decimal | None] = _amount()
    no_fuel: Mapped[Decimal | None] = _amount()
    weather: Mapped[Decimal | None] = _amount()
    commute: Mapped[Decimal | None] = _amount()
    total_hours: Mapped[Decimal | None] = _amount()
    work_volume: Mapped[Decimal | None] = _amount()
    paid_hours: Mapped[Decimal | None] = _amount()  # cost / unit_rate
    unit_rate: Mapped[Decimal | None] = _amount()
    cost: Mapped[Decimal | None] = _amount()


class LabContractorCost(_Fact, Base):
    __tablename__ = "lab_contractor_costs"
    __table_args__ = _fact_table("lab_contractor_costs")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    level: Mapped[str] = mapped_column(String(10), nullable=False)  # summary | detail (detail breaks a summary row down)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    contractor: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    group_title: Mapped[str | None] = mapped_column(String(500))
    location: Mapped[str | None] = mapped_column(String(500))
    machine_family: Mapped[str | None] = mapped_column(String(30))
    machine_count: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[Decimal | None] = _amount()
    unit_rate: Mapped[Decimal | None] = _amount()
    amount: Mapped[Decimal | None] = _amount()


class LabCostItem(_Fact, Base):
    __tablename__ = "lab_cost_items"
    __table_args__ = _fact_table("lab_cost_items")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # materials|consumables|running|labor|sales
    name: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unit: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[Decimal | None] = _amount()  # headcount for labor
    unit_price: Mapped[Decimal | None] = _amount()
    amount: Mapped[Decimal | None] = _amount()


class LabSheetTotal(_Fact, Base):
    """A total the file states itself (section subtotals, grand totals, footers of income sheets)."""

    __tablename__ = "lab_sheet_totals"
    __table_args__ = _fact_table("lab_sheet_totals")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    kind: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal | None] = _amount()


class LabEvmFact(_Fact, Base):
    """One project row of an EVM sheet. Money in rial (million-rial sheets are scaled, and flagged)."""

    __tablename__ = "lab_evm_facts"
    __table_args__ = _fact_table("lab_evm_facts")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    project: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str | None] = mapped_column(Text)
    contract_amount: Mapped[Decimal | None] = _amount()
    duration_months: Mapped[Decimal | None] = _ratio()
    avg_monthly: Mapped[Decimal | None] = _amount()
    planned_pct: Mapped[Decimal | None] = _ratio()  # as printed: its meaning differs between companies
    actual_pct: Mapped[Decimal | None] = _ratio()
    t: Mapped[Decimal | None] = _ratio()
    bcws: Mapped[Decimal | None] = _amount()
    pv: Mapped[Decimal | None] = _amount()
    ev: Mapped[Decimal | None] = _amount()
    ev_net: Mapped[Decimal | None] = _amount()
    ac: Mapped[Decimal | None] = _amount()
    cpi: Mapped[Decimal | None] = _ratio()
    spi: Mapped[Decimal | None] = _ratio()


class LabIncomeLine(_Fact, Base):
    __tablename__ = "lab_income_lines"
    __table_args__ = _fact_table("lab_income_lines")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    code: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(100))
    chapter: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[Decimal | None] = _amount()
    unit_rate: Mapped[Decimal | None] = _amount()
    amount: Mapped[Decimal | None] = _amount()
    amount_factored: Mapped[Decimal | None] = _amount()
    chapter_amount: Mapped[Decimal | None] = _amount()
    adjustment: Mapped[Decimal | None] = _amount()
    breakage_factor: Mapped[Decimal | None] = _ratio()
    overhead_factor: Mapped[Decimal | None] = _ratio()
    regional_factor: Mapped[Decimal | None] = _ratio()
    proposed_factor: Mapped[Decimal | None] = _ratio()
    index_base: Mapped[Decimal | None] = _ratio()
    index_work: Mapped[Decimal | None] = _ratio()
    adjustment_factor: Mapped[Decimal | None] = _ratio()


class LabReferenceRate(_Fact, Base):
    __tablename__ = "lab_reference_rates"
    __table_args__ = _fact_table("lab_reference_rates")

    file_id: Mapped[uuid.UUID] = _fk("lab_files", "CASCADE")
    sheet_id: Mapped[uuid.UUID] = _fk("lab_sheets", "CASCADE")
    block_id: Mapped[uuid.UUID | None] = _fk("lab_blocks", "SET NULL", nullable=True)
    company_id: Mapped[uuid.UUID | None] = _fk("lab_companies", "SET NULL", nullable=True)
    project_id: Mapped[uuid.UUID | None] = _fk("lab_projects", "SET NULL", nullable=True)

    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # machine_rate|contractor_rate|income_front
    name: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal | None] = _amount()


FACT_MODELS = {
    "machine": LabMachineUsage, "contractor": LabContractorCost, "cost_item": LabCostItem, "total": LabSheetTotal,
    "evm": LabEvmFact, "income": LabIncomeLine, "rate": LabReferenceRate,
}
