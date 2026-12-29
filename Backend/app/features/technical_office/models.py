"""Models of the technical-office module: contract → statement → income registration.

Contract linkage to an Orbit project is optional (`project_id` NULL = contract-only
project identified by its free-text `project_name`). Deleting a contract cascades to
its statements and incomes at the DB level (FK `ondelete=CASCADE`); the ORM
relationships only mirror that for in-session deletes.
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func, false
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _enum(cls, name: str) -> Enum:
    # Enums are stored by value ("active", "وضعیت", …), not by member name.
    return Enum(cls, name=name, values_callable=lambda c: [x.value for x in c])


class ContractStatus(str, enum.Enum):
    ACTIVE = "active"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class StatementType(str, enum.Enum):
    STATUS = "وضعیت"
    ADJUSTMENT = "تعدیل"
    DIFFERENCE = "مابه‌التفاوت"


class StatementSection(str, enum.Enum):
    WASTE = "پسماند"
    AR2 = "AR2"
    PURCHASE = "خرید(کالا)"
    EXECUTION = "اجرا"
    ENGINEERING = "مهندسی"
    MINE_CLEARANCE = "مین روبی"


class IncomeWorkflow(str, enum.Enum):
    DRAFT = "draft"
    FINAL = "final"


class ToContract(Base):
    __tablename__ = "to_contracts"
    __table_args__ = (UniqueConstraint("contract_no", "contractor_company", name="uq_to_contract_no_company"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Optional link to an Orbit project; contract-only projects keep project_name as their identity.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    province: Mapped[str | None] = mapped_column(String(100), nullable=True)
    discipline: Mapped[str | None] = mapped_column(String(200), nullable=True)
    executive_field: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Contract numbers are free text ("16/5497", "CCP-GS-1400-477") — never numeric.
    contract_no: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    contract_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    employer: Mapped[str | None] = mapped_column(String(500), nullable=True)
    duration_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contractor_company: Mapped[str] = mapped_column(String(300), index=True, nullable=False)
    supervisor: Mapped[str | None] = mapped_column(String(500), nullable=True)
    plan_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[ContractStatus] = mapped_column(
        _enum(ContractStatus, "to_contract_status"), default=ContractStatus.ACTIVE, server_default="active", nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    statements: Mapped[list["ToStatement"]] = relationship(back_populates="contract", cascade="all, delete-orphan")

    @property
    def display_name(self) -> str:
        return self.name or self.project_name or "قرارداد بدون نام"


class ToStatement(Base):
    __tablename__ = "to_statements"
    __table_args__ = (UniqueConstraint("contract_id", "type", "section", "statement_no", name="uq_to_statement"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contract_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("to_contracts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    type: Mapped[StatementType] = mapped_column(_enum(StatementType, "to_statement_type"), nullable=False)
    # NULL = the imported file had no «بخش»; NULLs never collide in uq_to_statement.
    section: Mapped[StatementSection | None] = mapped_column(String(50), nullable=True)
    # Statement numbers are free text ("1", "1-1", "قطعی", "3 (قطعی)", "2 بخش مهندسی").
    statement_no: Mapped[str] = mapped_column(String(100), nullable=False)
    period_from: Mapped[str | None] = mapped_column(String(20), nullable=True)
    period_to: Mapped[str | None] = mapped_column(String(20), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    is_final: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    contractor_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    contractor_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consultant_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    consultant_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    employer_approved: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    employer_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    contract: Mapped[ToContract] = relationship(back_populates="statements")
    incomes: Mapped[list["ToIncomeRegistration"]] = relationship(back_populates="statement", cascade="all, delete-orphan")


class ToIncomeRegistration(Base):
    """One income-registration letter under a statement.

    Both the rate and the amount of every deduction are stored; the rate is
    editable per row and the amount is computed/refreshed by the service unless
    the caller overrode it explicitly (see `calculation.compute_income_amounts`).
    `cumulative_gross_before` is the sum of amounts from earlier statements in the same
    contract, type, and section, regardless of finality; service refreshes it when statements change.
    """

    __tablename__ = "to_income_registrations"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    statement_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("to_statements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    letter_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    letter_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    insurance_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("1.6"), nullable=False)
    insurance_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    goodwork_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("10"), nullable=False)
    goodwork_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    commitment_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0"), nullable=False)
    commitment_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    # A fixed amount (no rate): advance deduction never derives from gross.
    advance_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal("0"), nullable=False)
    net_paid_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("10"), nullable=False)
    vat_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    net_receivable_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    cumulative_gross_before: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal("0"), nullable=False)
    workflow_status: Mapped[IncomeWorkflow] = mapped_column(
        _enum(IncomeWorkflow, "to_income_workflow"), default=IncomeWorkflow.DRAFT, server_default="draft", nullable=False
    )
    attachment_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attachment_content_type: Mapped[str | None] = mapped_column(String(200), nullable=True)
    attachment_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    statement: Mapped[ToStatement] = relationship(back_populates="incomes")


class ToCompanyProfile(Base):
    """Letterhead profile per contractor company (helper table for the PDF worksheet)."""

    __tablename__ = "to_company_profiles"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Exactly equals `contractor_company` on contracts; unique per company.
    name: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    registration_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    national_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    logo_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    footer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    letter_prefix: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
