"""Tables of the volume report module (`vr_*`). See .agents/flows/volume-report.md.

Only this module and the model registry import these; nothing else in Orbit depends on the module."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import get_settings
from app.core.database import Base

settings = get_settings()

_NIL_UUID = "00000000-0000-0000-0000-000000000000"


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda enum_cls: [e.value for e in enum_cls])


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(table: str, ondelete: str, *, nullable: bool = False, index: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(PG_UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete=ondelete), nullable=nullable, index=index)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class SiteKind(str, enum.Enum):
    ROAD = "road"
    MINING = "mining"
    OTHER = "other"


class PeriodType(str, enum.Enum):
    WEEK = "week"
    MONTH = "month"


class ReportStatus(str, enum.Enum):
    DRAFT = "draft"
    PROCESSING = "processing"
    AWAITING_USER = "awaiting_user"
    NEEDS_REVIEW = "needs_review"
    READY = "ready"
    PUBLISHED = "published"
    FAILED = "failed"


class FileStatus(str, enum.Enum):
    PENDING = "pending"
    PARSED = "parsed"
    FAILED = "failed"


class Dimension(str, enum.Enum):
    VOLUME = "volume"
    AREA = "area"
    LENGTH = "length"
    MASS = "mass"
    AREA_THICKNESS = "area_thickness"
    VOLUME_DISTANCE = "volume_distance"
    TIME = "time"
    NONPHYSICAL = "nonphysical"


class LexiconKind(str, enum.Enum):
    ITEM_HINT = "item_hint"
    ROLE = "role"
    HARD_EXCLUSION = "hard_exclusion"
    NOISE = "noise"


class Disposition(str, enum.Enum):
    COUNTED = "counted"
    EXCLUDED = "excluded"
    NONPHYSICAL = "nonphysical"
    UNMATCHED = "unmatched"
    NEEDS_INPUT = "needs_input"


class Role(str, enum.Enum):
    SUPPLY = "supply"
    EXECUTE = "execute"
    COMBINED = "combined"
    NA = "na"


class ExcludeReason(str, enum.Enum):
    SURCHARGE = "surcharge"
    DEMOLITION = "demolition"
    TRENCHING = "trenching"
    POINTING = "pointing"
    SITE_SETUP = "site_setup"
    DUPLICATE = "duplicate"
    HAUL_ONLY = "haul_only"
    NONPHYSICAL = "nonphysical"
    OTHER = "other"


class DecisionSource(str, enum.Enum):
    HUMAN = "human"
    SYSTEM = "system"
    AGENT = "agent"


class ClassificationSource(str, enum.Enum):
    MEMORY = "memory"
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class Effect(str, enum.Enum):
    COUNTED = "counted"
    SUPPLY_IGNORED = "supply_ignored"
    SUPPLY_ONLY_NOT_COUNTED = "supply_only_not_counted"
    DUPLICATE_IGNORED = "duplicate_ignored"
    EXCLUDED = "excluded"
    UNMATCHED = "unmatched"
    NONPHYSICAL = "nonphysical"
    UNIT_MISMATCH = "unit_mismatch"
    NO_CONVERSION = "no_conversion"
    SITE_KIND_MISMATCH = "site_kind_mismatch"
    NEEDS_INPUT = "needs_input"


class ResultScope(str, enum.Enum):
    SITE = "site"
    COMPANY = "company"
    HOLDING = "holding"


class RunStatus(str, enum.Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    AWAITING_USER = "awaiting_user"
    FAILED = "failed"
    CANCELLED = "cancelled"


class QuestionKind(str, enum.Enum):
    CHOICE = "choice"
    MULTI_CHOICE = "multi_choice"
    NUMBER = "number"
    TEXT = "text"
    CONFIRM_GROUP = "confirm_group"


class QuestionStatus(str, enum.Enum):
    OPEN = "open"
    ANSWERED = "answered"
    SKIPPED = "skipped"
    SUPERSEDED = "superseded"


class Company(Base):
    __tablename__ = "vr_companies"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    aliases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    # Visual master data (فاز ۱): brand hex color (e.g. "#d97706") and logo path/URL (e.g. "/volume-reports/logo_abadgaran.png").
    # NULL falls back to the frontend's default palette/logos so existing companies keep working seamlessly.
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = _now()


class Site(Base):
    """A workshop (کارگاه): one operational project of a company, found by name on the income sheets."""

    __tablename__ = "vr_sites"
    __table_args__ = (
        UniqueConstraint("company_id", "name_norm", name="uq_vr_sites_company_name"),
        UniqueConstraint("company_id", "project_code", name="uq_vr_sites_company_code"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    company_id: Mapped[uuid.UUID] = _fk("vr_companies", "CASCADE")
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    name_norm: Mapped[str] = mapped_column(String(500), nullable=False)
    # Stable cross-file code of the project («کد پروژه واحد»): the display name may drift, the code may not.
    project_code: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    aliases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    kind: Mapped[SiteKind] = mapped_column(_enum(SiteKind, "vr_site_kind"), default=SiteKind.ROAD, nullable=False)
    # False until a human confirms `kind`; the publish gate (strict) refuses unconfirmed sites.
    kind_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = _now()


class Report(Base):
    __tablename__ = "vr_reports"

    id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = _fk("projects", "CASCADE", index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    period_type: Mapped[PeriodType] = mapped_column(_enum(PeriodType, "vr_period_type"), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    period_label: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[ReportStatus] = mapped_column(
        _enum(ReportStatus, "vr_report_status"), default=ReportStatus.DRAFT, nullable=False, index=True
    )
    progress: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    narratives: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False, server_default=text("'{}'::jsonb"))
    # Where the period's PV comes from: auto = the forecast / PV-plan sources, manual = the values typed per project (vr_pv_overrides).
    pv_mode: Mapped[str] = mapped_column(String(10), nullable=False, default="auto", server_default="auto")
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    supersedes_id: Mapped[uuid.UUID | None] = _fk("vr_reports", "SET NULL", nullable=True)
    created_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    catalog_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ReportFile(Base):
    __tablename__ = "vr_report_files"
    __table_args__ = (UniqueConstraint("report_id", "document_id", name="uq_vr_report_files_doc"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    # SET NULL: deleting the source document must not break a report; filename/hash below are snapshots.
    document_id: Mapped[uuid.UUID | None] = _fk("documents", "SET NULL", nullable=True)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    company_id: Mapped[uuid.UUID] = _fk("vr_companies", "RESTRICT")
    status: Mapped[FileStatus] = mapped_column(_enum(FileStatus, "vr_file_status"), default=FileStatus.PENDING, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sheet_log: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    warnings: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    suggested_company: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # period = a normal report file; monthly_plan = a forecast for a whole month, spread over the days of the next period.
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="period", server_default="period")
    plan_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    plan_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Which period a forecast file is for: auto = read it from the titles / file name (undated = the next period), this_period = a
    # forecast of the report's own period (supplies PV only), next_period = the plan of the period after it.
    forecast_for: Mapped[str] = mapped_column(String(12), nullable=False, default="auto", server_default="auto")
    # The period most of the file's sheet titles name (Gregorian); NULL when none does. Titles are often a copy of last week's.
    title_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    title_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    # name_norm → site_id (string) | "new", confirmed in the review-ahead step. Unknown keys are ignored by the pipeline,
    # so a re-selected file whose sheets changed can never crash a run.
    site_overrides: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = _now()


class Line(Base):
    """A non-zero quantity row of an income sheet, exactly as read (no model ever sees `quantity`)."""

    __tablename__ = "vr_lines"
    __table_args__ = (UniqueConstraint("report_file_id", "sheet_name", "row_no", name="uq_vr_lines_row"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    site_id: Mapped[uuid.UUID] = _fk("vr_sites", "RESTRICT", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    section_heading: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_raw: Mapped[str] = mapped_column(Text, nullable=False)
    description_norm: Mapped[str] = mapped_column(Text, nullable=False)
    tokens: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    unit_raw: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    unit_norm: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_dim: Mapped[Dimension] = mapped_column(_enum(Dimension, "vr_dimension"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    flags: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    group_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # actual = the report's own period; planned = the forecast sheet, i.e. the period right after `period_end`.
    basis: Mapped[str] = mapped_column(String(10), nullable=False, default="actual", server_default="actual")
    created_at: Mapped[datetime] = _now()


class EvmRow(Base):
    """One row of an EVM summary sheet exactly as read: a project of a company, or the sheet's own "جمع" row (is_total).

    Rial amounts; `cpi`/`spi` are the printed ratios and are NULL when an operand is missing (the sheet prints 0.00 then).
    `basis`: actual = the report's own period, planned = the forecast for the period after it (same as vr_lines)."""

    __tablename__ = "vr_evm_rows"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    basis: Mapped[str] = mapped_column(String(10), nullable=False, default="actual", server_default="actual")
    project_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_total: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contract_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    bcws: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    pv: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    ev: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    ev_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    ac: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    cpi: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    spi: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    # The period the sheet's title names (forecast sheets: "از 1405/08/18 الی 1405/08/24"); NULL when it names none.
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = _now()


class PvOverride(Base):
    """PV typed by the user for one project of one report (rial). Only used while the report's `pv_mode` is "manual"."""

    __tablename__ = "vr_pv_overrides"
    __table_args__ = (UniqueConstraint("report_id", "company_id", "project_key", name="uq_vr_pv_overrides_project"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    company_id: Mapped[uuid.UUID] = _fk("vr_companies", "CASCADE")
    project_key: Mapped[str] = mapped_column(Text, nullable=False)  # normalized project name (how EVM rows are matched)
    project_name: Mapped[str] = mapped_column(Text, nullable=False)
    pv: Mapped[Decimal] = mapped_column(Numeric(24, 2), nullable=False)
    created_at: Mapped[datetime] = _now()


class EvmExclusion(Base):
    """A project the user removed from the report's EVM (it has nothing to say: a plan-only row, a duplicate, a sibling project).
    Matched by normalized name so it survives a new run / re-read of the files; hidden from every total and from the presentation."""

    __tablename__ = "vr_evm_exclusions"
    __table_args__ = (UniqueConstraint("report_id", "company_id", "project_key", name="uq_vr_evm_exclusions_project"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    company_id: Mapped[uuid.UUID] = _fk("vr_companies", "CASCADE")
    project_key: Mapped[str] = mapped_column(Text, nullable=False)
    project_name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _now()


class PvPlanRow(Base):
    """One project of a monthly PV plan file: the month's planned work value (rial). The period's PV is its share by days."""

    __tablename__ = "vr_pv_plan_rows"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    project_name: Mapped[str] = mapped_column(Text, nullable=False)
    pv_month: Mapped[Decimal] = mapped_column(Numeric(24, 2), nullable=False)
    created_at: Mapped[datetime] = _now()


class IncomeTotal(Base):
    """The totals block of one income sheet (one project): statement before/after the coefficients, price adjustment, total
    income and the cumulative statement. Rial. A value the sheet does not print is NULL."""

    __tablename__ = "vr_income_totals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    basis: Mapped[str] = mapped_column(String(10), nullable=False, default="actual", server_default="actual")
    statement_base: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    statement_coef: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    adjustment: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    income_total: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    cumulative: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    created_at: Mapped[datetime] = _now()


class Item(Base):
    """Catalog entry (one of the reported activities). Editable: adding an item needs no code change."""

    __tablename__ = "vr_items"

    id: Mapped[uuid.UUID] = _uuid_pk()
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title_fa: Mapped[str] = mapped_column(String(200), nullable=False)
    description_fa: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dimension: Mapped[Dimension] = mapped_column(_enum(Dimension, "vr_dimension"), nullable=False)
    output_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    decimals: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_rollup: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rollup_of: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    mining_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LexiconEntry(Base):
    __tablename__ = "vr_lexicon"

    id: Mapped[uuid.UUID] = _uuid_pk()
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    phrases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    kind: Mapped[LexiconKind] = mapped_column(_enum(LexiconKind, "vr_lexicon_kind"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Decision(Base):
    """Memory of human-confirmed classifications. Only confirmed decisions or system rules are ever stored here."""

    __tablename__ = "vr_decisions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description_norm: Mapped[str] = mapped_column(Text, nullable=False)
    unit_norm: Mapped[str] = mapped_column(String(20), nullable=False)
    site_kind: Mapped[SiteKind] = mapped_column(_enum(SiteKind, "vr_site_kind"), nullable=False)
    disposition: Mapped[Disposition] = mapped_column(_enum(Disposition, "vr_disposition"), nullable=False)
    item_id: Mapped[uuid.UUID | None] = _fk("vr_items", "SET NULL", nullable=True)
    role: Mapped[Role] = mapped_column(_enum(Role, "vr_role"), default=Role.NA, nullable=False)
    exclude_reason: Mapped[ExcludeReason | None] = mapped_column(_enum(ExcludeReason, "vr_exclude_reason"), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(settings.embedding_dimensions), nullable=True)
    hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[DecisionSource] = mapped_column(_enum(DecisionSource, "vr_decision_source"), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_report_id: Mapped[uuid.UUID | None] = _fk("vr_reports", "SET NULL", nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    catalog_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = _now()


class Classification(Base):
    """The decision for one unique group (description + unit + site kind) within one report."""

    __tablename__ = "vr_classifications"
    __table_args__ = (UniqueConstraint("report_id", "group_key", name="uq_vr_classifications_group"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    group_key: Mapped[str] = mapped_column(String(64), nullable=False)
    disposition: Mapped[Disposition] = mapped_column(_enum(Disposition, "vr_disposition"), nullable=False)
    item_id: Mapped[uuid.UUID | None] = _fk("vr_items", "SET NULL", nullable=True)
    role: Mapped[Role] = mapped_column(_enum(Role, "vr_role"), default=Role.NA, nullable=False)
    exclude_reason: Mapped[ExcludeReason | None] = mapped_column(_enum(ExcludeReason, "vr_exclude_reason"), nullable=True)
    source: Mapped[ClassificationSource] = mapped_column(_enum(ClassificationSource, "vr_class_source"), nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision_id: Mapped[uuid.UUID | None] = _fk("vr_decisions", "SET NULL", nullable=True)
    decided_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LineResult(Base):
    """Computed outcome of each line; rebuilt on every resolve (never edited by hand)."""

    __tablename__ = "vr_line_results"

    line_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("vr_lines.id", ondelete="CASCADE"), primary_key=True
    )
    effect: Mapped[Effect] = mapped_column(_enum(Effect, "vr_effect"), nullable=False)
    item_id: Mapped[uuid.UUID | None] = _fk("vr_items", "SET NULL", nullable=True)
    output_qty: Mapped[Decimal | None] = mapped_column(Numeric(20, 4), nullable=True)
    output_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    unconfirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Conversion(Base):
    """Unit-conversion parameter (density, thickness, cross-section). Priority: site+item > item > global."""

    __tablename__ = "vr_conversions"
    __table_args__ = (
        Index(
            "uq_vr_conversions_scope",
            "key",
            text(f"coalesce(item_id, '{_NIL_UUID}'::uuid)"),
            text(f"coalesce(site_id, '{_NIL_UUID}'::uuid)"),
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    item_id: Mapped[uuid.UUID | None] = _fk("vr_items", "CASCADE", nullable=True)
    site_id: Mapped[uuid.UUID | None] = _fk("vr_sites", "CASCADE", nullable=True)
    value: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ItemRule(Base):
    """Sub-rule of an item: lines whose description contains a phrase are converted `source_unit -> item output unit`
    by a fixed factor (e.g. culvert slab: 1 m2 = 2 m3 of concrete). Beats the generic conversion graph."""

    __tablename__ = "vr_item_rules"

    id: Mapped[uuid.UUID] = _uuid_pk()
    item_id: Mapped[uuid.UUID] = _fk("vr_items", "CASCADE", index=True)
    site_id: Mapped[uuid.UUID | None] = _fk("vr_sites", "CASCADE", nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    phrases: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    factor: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Result(Base):
    __tablename__ = "vr_results"
    __table_args__ = (
        Index(
            "uq_vr_results_cell",
            "report_id",
            "scope",
            "basis",
            text(f"coalesce(company_id, '{_NIL_UUID}'::uuid)"),
            text(f"coalesce(site_id, '{_NIL_UUID}'::uuid)"),
            "item_id",
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    scope: Mapped[ResultScope] = mapped_column(_enum(ResultScope, "vr_result_scope"), nullable=False)
    basis: Mapped[str] = mapped_column(String(10), nullable=False, default="actual", server_default="actual")
    company_id: Mapped[uuid.UUID | None] = _fk("vr_companies", "CASCADE", nullable=True)
    site_id: Mapped[uuid.UUID | None] = _fk("vr_sites", "CASCADE", nullable=True)
    item_id: Mapped[uuid.UUID] = _fk("vr_items", "CASCADE")
    qty: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    n_lines: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    has_unconfirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Snapshot(Base):
    __tablename__ = "vr_snapshots"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    catalog_version: Mapped[int] = mapped_column(Integer, nullable=False)
    catalog_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    created_at: Mapped[datetime] = _now()

    __table_args__ = (UniqueConstraint("report_id", name="uq_vr_snapshots_report"),)


class AgentRun(Base):
    __tablename__ = "vr_agent_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    pass_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, "vr_run_status"), default=RunStatus.RUNNING, nullable=False)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    steps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentStep(Base):
    """Audit trail of tool calls. Never holds quantities."""

    __tablename__ = "vr_agent_steps"

    id: Mapped[uuid.UUID] = _uuid_pk()
    run_id: Mapped[uuid.UUID] = _fk("vr_agent_runs", "CASCADE", index=True)
    step_no: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    arguments: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    result_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = _now()


class Activity(Base):
    """Append-only, user-facing timeline of what a report job did (never holds quantities). `id` is the cursor for polling."""

    __tablename__ = "vr_activity"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    phase: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="info", nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = _now()


class Question(Base):
    __tablename__ = "vr_questions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE", index=True)
    run_id: Mapped[uuid.UUID | None] = _fk("vr_agent_runs", "SET NULL", nullable=True)
    kind: Mapped[QuestionKind] = mapped_column(_enum(QuestionKind, "vr_question_kind"), nullable=False)
    spec: Mapped[dict] = mapped_column(JSONB, nullable=False)
    group_keys: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    impact_score: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    status: Mapped[QuestionStatus] = mapped_column(
        _enum(QuestionStatus, "vr_question_status"), default=QuestionStatus.OPEN, nullable=False
    )
    answer: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    answered_by: Mapped[uuid.UUID | None] = _fk("users", "SET NULL", nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _now()


class Setting(Base):
    __tablename__ = "vr_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict | int | str | list] = mapped_column(JSONB, nullable=False)


class ExpenseRow(Base):
    """One row of a weekly expense sheet ("گزارش هزینه پروژه"): a machine, a subcontractor, a material/consumable/
    running-cost line, the labor line, or a total (name IS NULL). Opt-in (`vr_analytics_enabled`): failures are
    warnings on the file, never a failed report. Rial amounts; never shown to the LLM."""

    __tablename__ = "vr_expense_rows"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # machine | subcontractor | material | consumable | running | labor | total
    section: Mapped[str] = mapped_column(String(20), nullable=False)
    # None on section-total rows (name IS NULL marks a "جمع (ریال)" line, so summaries never double count).
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    code: Mapped[str | None] = mapped_column(Text, nullable=True)
    statuses: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # active/ready/broken/no_driver/no_fuel
    hours: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    unit_rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 4), nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "month" | "project_to_date" | "year_to_date" — set only on section == "total" rows.
    cost_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    headcount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    # The sheet title's site text, kept verbatim even when no site matched (audit A5: review fodder, never a guess).
    raw_site_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The site its title names, matched against the company's existing sites (lookup only: never creates one).
    site_id: Mapped[uuid.UUID | None] = _fk("vr_sites", "SET NULL", nullable=True)
    created_at: Mapped[datetime] = _now()


class LinePrice(Base):
    """Unit price / totals of one income-sheet row in the coefficient layout («قیمت واحد» + ضرایب), keyed like
    `vr_lines` (report_file, sheet, row_no) but written by a separate opt-in pass, so prices can never alter what
    the quantities say. Money is read by code and stays out of every prompt."""

    __tablename__ = "vr_line_prices"
    __table_args__ = (UniqueConstraint("report_file_id", "sheet_name", "row_no", name="uq_vr_line_prices_row"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    # quantity | lump ("مقطوع": the price column holds the lump sum)
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="quantity", server_default="quantity")
    # Self-contained row text/quantity (audit A2): a price whose quantity line is absent still shows what it prices,
    # without depending on the join to `vr_lines`.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(200), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 4), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    base_total: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    adjusted_total: Mapped[Decimal | None] = mapped_column(Numeric(24, 2), nullable=True)
    created_at: Mapped[datetime] = _now()


class RawSheet(Base):
    """Raw grid of every visible sheet of one file (opt-in analytics pass): the archive that lets a future parser
    read old files again without re-uploading them. Grid values are JSON-safe (str | int | float | None), rows/cols
    capped; this is data storage, not parsing — the LLM never sees it."""

    __tablename__ = "vr_raw_sheets"
    __table_args__ = (UniqueConstraint("report_file_id", "sheet_name", name="uq_vr_raw_sheets_sheet"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_file_id: Mapped[uuid.UUID] = _fk("vr_report_files", "CASCADE", index=True)
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # The probe's classification at capture time: income | planned | expense | evm | summary | other | hidden | pv_plan.
    probe_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    col_count: Mapped[int] = mapped_column(Integer, nullable=False)
    rows: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = _now()


class WeeklyPack(Base):
    """Auto-generated weekly executive pack (فاز ۱: گزارش هفتگی خودکار): Persian management PDF + multi-sheet
    summary XLSX + the exact receipt timestamps of the source files used to build it."""

    __tablename__ = "vr_weekly_packs"
    __table_args__ = (UniqueConstraint("report_id", name="uq_vr_weekly_packs_report"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = _fk("vr_reports", "CASCADE")
    # generating | ready | failed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="generating", server_default="generating")
    # auto (triggered on READY/PUBLISHED) | manual (user requested generate/download)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False, default="manual", server_default="manual")
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Relative paths under `settings.upload_dir` (e.g. "vr_packs/<report_id>/weekly-report.pdf").
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    xlsx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    files_snapshot: Mapped[list] = mapped_column(JSONB, default=list, nullable=False, server_default=text("'[]'::jsonb"))
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

