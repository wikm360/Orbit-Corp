"""Approved company-budget versions and their normalized financial lines."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class BudgetVersion(Base):
    __tablename__ = "budget_versions"
    __table_args__ = (UniqueConstraint("fiscal_year", "version_number", name="uq_budget_version_year_number"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", server_default="draft", index=True)
    approval_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="million_rial")
    annual_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    validation: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lines: Mapped[list["BudgetLine"]] = relationship(back_populates="version", cascade="all, delete-orphan", order_by="BudgetLine.category_key")


class BudgetLine(Base):
    __tablename__ = "budget_lines"
    __table_args__ = (UniqueConstraint("version_id", "category_key", name="uq_budget_line_version_category"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("budget_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    category_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    annual_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    source_sheet: Mapped[str] = mapped_column(String(64), nullable=False)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version: Mapped[BudgetVersion] = relationship(back_populates="lines")


class BudgetPeriodInput(Base):
    """Manual monthly inputs of one fiscal month: paid headcount and operating revenue/expense not yet posted.

    Amounts are in Rial. The unrecorded revenue/expense are ADDED to the operating revenue (4110) / operating
    cost of that month; a headcount REPLACES the payroll database's count for that month.
    """

    __tablename__ = "budget_period_inputs"
    __table_args__ = (
        UniqueConstraint("fiscal_year", "fiscal_month", name="uq_budget_period_input_year_month"),
        CheckConstraint("fiscal_month BETWEEN 1 AND 12", name="ck_budget_period_input_month"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    fiscal_month: Mapped[int] = mapped_column(Integer, nullable=False)
    headcount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unrecorded_operating_revenue: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False, default=Decimal("0"), server_default="0")
    unrecorded_operating_expense: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False, default=Decimal("0"), server_default="0")
    updated_by: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
