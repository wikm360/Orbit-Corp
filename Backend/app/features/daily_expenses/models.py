"""Models of the daily-expenses module: spoken/typed expense invoices → ONE Rahkaran voucher draft.

One submission (a transcript made of voice clips and/or pasted text) = one batch = exactly one Rahkaran document.
The transcript holds N invoices (`de_entries`); the run builds `de_voucher_lines`: one DEBIT line per invoice
(expense moein, level 4 = project, level 5 = the person) and CREDIT lines for the person(s)
(111904 prepayment first, then 211xxx — or 111003 for a petty-cash holder), in the real Rahkaran shape.
Job state lives on the batch (survives page refreshes) exactly like `dp_batches`.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func, false, true
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Plain strings (not PG enums) so a new state never needs ALTER TYPE (same choice as messages.transcription_status).
STATUS_DRAFT = "draft"  # transcript stored, nothing analysed
STATUS_ANALYZING = "analyzing"
STATUS_ANALYZED = "analyzed"  # entries extracted + matched — reviewable
STATUS_PROCESSING = "processing"  # run in progress
STATUS_READY = "ready"  # voucher lines stored, export possible
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"


class DeBatch(Base):
    __tablename__ = "de_batches"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_DRAFT, server_default=STATUS_DRAFT, nullable=False)
    # Voice clips are transcribed and APPENDED here; the user may edit the whole text before analysing.
    transcript: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    # [{seq, kind: voice|text, duration_seconds?, chars}] — provenance only, the audio itself is not stored here.
    clips: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    default_project_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # --- derived at analysis (rule: the voucher takes the LAST invoice's date; sub-number = ناسین document number) ---
    voucher_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # jalali yyyy/mm/dd
    # Jalali date of the latest voucher already in Rahkaran (read at analysis, refreshed at run): the new voucher takes it.
    rahkaran_last_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sub_number: Mapped[str | None] = mapped_column(String(20), nullable=True)  # «شماره فرعی»
    header_description: Mapped[str | None] = mapped_column(Text, nullable=True)  # «شرح» of the voucher (user-editable)
    # Names of derived fields the user typed by hand (voucher_date | sub_number | header_description): never re-derived.
    overrides: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    input_total: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0, server_default="0", nullable=False)
    warnings: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    # --- background-job state ---
    job_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # analyze | run
    job_state: Mapped[str | None] = mapped_column(String(20), nullable=True)  # running | done | failed | cancelled
    job_progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    job_stage: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    last_run: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # {line_count, debit_total, credit_total, balanced}
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    entries: Mapped[list["DeEntry"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    lines: Mapped[list["DeVoucherLine"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    events: Mapped[list["DeJobEvent"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class DeJobEvent(Base):
    __tablename__ = "de_job_events"
    __table_args__ = (UniqueConstraint("batch_id", "seq", name="uq_de_job_event_seq"),)

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("de_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[str] = mapped_column(String(10), default="info", server_default="info", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DeBatch] = relationship(back_populates="events")


class DeEntry(Base):
    """One spoken invoice (or a group of `invoice_count` invoices sharing one amount)."""

    __tablename__ = "de_entries"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("de_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    entry_no: Mapped[int] = mapped_column(Integer, nullable=False)  # order of appearance, 1..n
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # the cleaned snippet the model read this from
    # --- extracted (numbers/dates come from numbers_fa, never from the model) ---
    payee_name: Mapped[str | None] = mapped_column(String(500), nullable=True)  # «در وجه …» as spoken
    payee_norm: Mapped[str] = mapped_column(String(500), default="", server_default="", nullable=False)
    project_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    project_norm: Mapped[str] = mapped_column(String(500), default="", server_default="", nullable=False)
    category_text: Mapped[str | None] = mapped_column(String(300), nullable=True)  # «مصالح» / «خوراکی»
    items: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)  # short item nouns
    vendor: Mapped[str | None] = mapped_column(String(300), nullable=True)  # shop / invoice stamp as spoken
    # Rahkaran account of that shop: the DEBIT line's level 5 when found (else the payee, as before).
    vendor_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    vendor_matched_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    invoice_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    invoice_number: Mapped[str | None] = mapped_column(String(60), nullable=True)  # the seller's own invoice no.
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)  # rial
    amount_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # jalali yyyy/mm/dd
    date_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_number: Mapped[str | None] = mapped_column(String(20), nullable=True)  # ناسین document number of this invoice
    doc_number_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # --- expense classification (debit moein) ---
    expense_moein: Mapped[str | None] = mapped_column(String(20), nullable=True)
    expense_source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # alias | llm | history | manual
    # --- person matching (same ladder as daily payments) ---
    level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    matched_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    match_source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    suggested_level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    suggested_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Level-5/4 project code actually used (resolved from the name at analysis, or typed by the user).
    project_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # --- project suggestion from the person's history (never applied without the user) ---
    suggested_project_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    suggested_project_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # manual override of the line description
    flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    project_candidates: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DeBatch] = relationship(back_populates="entries")
    lines: Mapped[list["DeVoucherLine"]] = relationship(back_populates="entry")


class DeVoucherLine(Base):
    __tablename__ = "de_voucher_lines"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("de_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Debit lines point at their invoice; credit lines (one per person/project, may cover many invoices) have none.
    entry_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("de_entries.id", ondelete="SET NULL"), index=True, nullable=True
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..n across the document
    side: Mapped[str] = mapped_column(String(6), nullable=False)  # debit | credit
    moein_code: Mapped[str] = mapped_column(String(20), nullable=False)
    level4_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    level5_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    debit: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0, server_default="0", nullable=False)
    credit: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0, server_default="0", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)
    decision_trace: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch: Mapped[DeBatch] = relationship(back_populates="lines")
    entry: Mapped[DeEntry | None] = relationship(back_populates="lines")


class DeExpenseMoein(Base):
    """Catalog of expense moeins the model may choose from (closed set — it can never invent a code).
    `l5_kind` = what level 5 holds on the DEBIT line for this moein, measured on real vouchers:
    person (the payee) | equipment (a machine cost-center, 41/42/43xxxx — not resolved in v1) ."""

    __tablename__ = "de_expense_moeins"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sl_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    short_label: Mapped[str] = mapped_column(String(100), nullable=False)  # the word used in descriptions: «مصرفی»
    l5_kind: Mapped[str] = mapped_column(String(12), default="person", server_default="person", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)


class DeExpenseAlias(Base):
    """User-confirmed «category words → expense moein» memory (first rung of the classifier)."""

    __tablename__ = "de_expense_aliases"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    keyword_norm: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    sl_code: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
