"""Models of the daily-payments module: uploaded payment sheet → Rahkaran voucher draft.

One upload = one batch = exactly one Rahkaran accounting document (owner-confirmed
rule), so every voucher line of a batch carries auxiliary row number 1 while
`line_no` runs 1..n. Match results from the preview (`level4_code`, suggestions,
sheba) are persisted on `dp_rows` so manual fixes survive until `run` builds the
final `dp_voucher_lines` with a full decision trace for the accountant's audit.
"""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func, false, true
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _enum(cls, name: str) -> Enum:
    # Enums are stored by value, not by member name (project-wide convention).
    return Enum(cls, name=name, values_callable=lambda c: [x.value for x in c])


class BatchStatus(str, enum.Enum):
    DRAFT = "draft"  # rows parsed, nothing matched yet
    PROCESSING = "processing"  # run in progress (Rahkaran queries + decision)
    READY = "ready"  # voucher lines stored, export possible
    FAILED = "failed"  # run errored; batch stays inspectable
    CANCELLED = "cancelled"  # a run/preview job was cancelled by the user


class JobState(str, enum.Enum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DpBatch(Base):
    __tablename__ = "dp_batches"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[BatchStatus] = mapped_column(
        _enum(BatchStatus, "dp_batch_status"), default=BatchStatus.DRAFT, server_default="draft", nullable=False
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    # SHA-256 of the upload; a repeat upload gets a `duplicate_upload` warning (the batch is still created).
    content_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    # Sum of the parsed expense amounts; compared against the sheet's own جمع row (file_total).
    input_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    file_total: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    warnings: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # --- background-job state (survives page refreshes; the API process runs the task, the DB holds the truth) ---
    job_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # preview | run (the LAST job)
    job_state: Mapped[str | None] = mapped_column(String(20), nullable=True)  # running | done | failed | cancelled
    job_progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    job_stage: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    # Result summary of the last run: {line_count, debit_total, totals_match} (mirrors the old RunResult).
    last_run: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    rows: Mapped[list["DpRow"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    lines: Mapped[list["DpVoucherLine"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    events: Mapped[list["DpJobEvent"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class DpJobEvent(Base):
    """One progress-log line of a preview/run job, written as it happens so the UI (and the accountant)
    can follow every Rahkaran query, LLM answer and decision — the audit trail of a slow step."""

    __tablename__ = "dp_job_events"
    __table_args__ = (UniqueConstraint("batch_id", "seq", name="uq_dp_job_event_seq"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("dp_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..n per batch, ordered log line number
    level: Mapped[str] = mapped_column(String(10), default="info", server_default="info", nullable=False)  # info|warn|error
    message: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DpBatch] = relationship(back_populates="events")


class DpRow(Base):
    __tablename__ = "dp_rows"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("dp_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    sheet_name: Mapped[str] = mapped_column(String(200), nullable=False)
    raw_name: Mapped[str] = mapped_column(Text, nullable=False)
    name_norm: Mapped[str] = mapped_column(String(500), nullable=False)
    project_name: Mapped[str] = mapped_column(String(500), nullable=False)
    project_name_norm: Mapped[str] = mapped_column(String(500), nullable=False)
    # Jalali `yyyy/mm/dd` of the input row; goes verbatim into the voucher line date (R3).
    voucher_date: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    # واریزی column: stored for reference only, never enters the voucher (R4).
    deposited: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)

    # --- preview state (persisted so manual fixes survive until run) ---
    level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    matched_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # alias | exact | fuzzy | llm | manual | unmatched — how level4_code was found.
    match_source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # LLM proposals are stored but never auto-applied; the user accepts them via the row endpoint.
    suggested_level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    suggested_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sheba: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Manual description override; None = build from the R9 template at run time.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # Project candidates [{code,title,tier?,score?,activity?}] when the project name was ambiguous/only suggested.
    project_candidates: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # True once the user explicitly confirmed a fuzzy/LLM match (or supplied the code manually).
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DpBatch] = relationship(back_populates="rows")
    lines: Mapped[list["DpVoucherLine"]] = relationship(back_populates="row", cascade="all, delete-orphan")


class DpVoucherLine(Base):
    __tablename__ = "dp_voucher_lines"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("dp_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    row_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("dp_rows.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 1..n continuous across the whole document (R2); auxiliary row number is always 1.
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    moein_code: Mapped[str] = mapped_column(String(20), nullable=False)
    level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    level5_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Expense sits on debit only; credit side is deliberately absent from this file (R1).
    debit: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sheba: Mapped[str | None] = mapped_column(String(40), nullable=True)
    flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # Which rule fired, observed balances, match source, rules_version — the accountant's audit trail.
    decision_trace: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DpBatch] = relationship(back_populates="lines")
    row: Mapped[DpRow] = relationship(back_populates="lines")


class DpProjectCode(Base):
    """Project name → level-5 code mapping (seeded from codes.txt). Missing project = empty level 5, never a blocker (R5)."""

    __tablename__ = "dp_project_codes"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_name_norm: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    # manual (user/API) | seed (codes.txt) | auto (found by the job: fuzzy match on registered names or a unique
    # Rahkaran 66xxxx center) — auto rows are reviewable; `matched_title` = what it was matched against.
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual", nullable=False)
    matched_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DpPersonAlias(Base):
    """Confirmed person-name → level-4 code memory; first rung of the matching ladder (pattern: vr_decisions)."""

    __tablename__ = "dp_person_aliases"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    alias_norm: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    level4_code: Mapped[str] = mapped_column(String(20), nullable=False)
    person_name: Mapped[str] = mapped_column(String(500), nullable=False)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
