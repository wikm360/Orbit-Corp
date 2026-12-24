"""Pydantic schemas of the daily-expenses module (Decimals serialize as strings — repo-wide money convention)."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BatchCreate(BaseModel):
    transcript: str | None = Field(default=None, description="Typed/pasted text; voice clips are added with POST /{id}/voice")
    default_project_name: str | None = None


class BatchUpdate(BaseModel):
    transcript: str | None = None
    default_project_name: str | None = None
    # Hand-typed overrides of the derived voucher fields (they stop being re-derived).
    voucher_date: str | None = Field(default=None, pattern=r"^\d{4}/\d{2}/\d{2}$")
    sub_number: str | None = Field(default=None, max_length=20)
    header_description: str | None = None


class LineRead(ORM):
    id: uuid.UUID
    entry_id: uuid.UUID | None = None
    line_no: int
    side: str
    moein_code: str
    level4_code: str | None = None
    level5_code: str | None = None
    debit: Decimal
    credit: Decimal
    description: str
    flags: list = []
    decision_trace: dict = {}


class EntryRead(ORM):
    id: uuid.UUID
    entry_no: int
    source_text: str | None = None
    payee_name: str | None = None
    project_name: str | None = None
    project_code: str | None = None
    category_text: str | None = None
    items: list = []
    vendor: str | None = None
    vendor_code: str | None = None
    vendor_matched_name: str | None = None
    invoice_count: int = 1
    invoice_number: str | None = None
    amount: Decimal | None = None
    amount_text: str | None = None
    entry_date: str | None = None
    date_text: str | None = None
    doc_number: str | None = None
    expense_moein: str | None = None
    expense_source: str | None = None
    level4_code: str | None = None
    matched_name: str | None = None
    match_source: str | None = None
    suggested_level4_code: str | None = None
    suggested_name: str | None = None
    suggested_project_code: str | None = None
    suggested_project_name: str | None = None
    description: str | None = None
    flags: list = []
    project_candidates: list = []
    confirmed: bool = False


class BatchRead(ORM):
    id: uuid.UUID
    status: str
    transcript: str = ""
    clips: list = []
    default_project_name: str | None = None
    voucher_date: str | None = None
    rahkaran_last_date: str | None = None
    sub_number: str | None = None
    header_description: str | None = None
    overrides: list = []
    input_total: Decimal = Decimal("0")
    warnings: list = []
    entry_count: int = 0
    line_count: int = 0
    job_type: str | None = None
    job_state: str | None = None
    job_progress: int = 0
    job_stage: str | None = None
    cancel_requested: bool = False
    last_run: dict | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime


class BatchDetail(BatchRead):
    entries: list[EntryRead] = []
    lines: list[LineRead] = []


class BatchPage(BaseModel):
    items: list[BatchRead]
    total: int


class EntryUpdate(BaseModel):
    """Manual fixes of one invoice. Only the fields sent change."""

    payee_name: str | None = None
    project_name: str | None = None
    project_code: str | None = Field(default=None, max_length=20)
    category_text: str | None = None
    items: list[str] | None = None
    vendor: str | None = None
    vendor_code: str | None = Field(default=None, max_length=20)  # Rahkaran account of the shop (""/null = clear)
    vendor_matched_name: str | None = None
    confirm_vendor: bool = False  # accept an automatic (fuzzy / payment-evidence) vendor match
    remember_vendor: bool = False  # with vendor_code: store «spoken shop → account» in the shared alias memory
    invoice_count: int | None = Field(default=None, ge=1, le=500)
    invoice_number: str | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    entry_date: str | None = Field(default=None, pattern=r"^\d{4}/\d{2}/\d{2}$")
    doc_number: str | None = Field(default=None, max_length=20)
    expense_moein: str | None = Field(default=None, max_length=20)
    remember_category: bool = False  # also store «category words → this moein» in the alias memory
    level4_code: str | None = Field(default=None, max_length=20)
    matched_name: str | None = None
    description: str | None = None
    accept_suggestion: bool = False  # take the model's person proposal
    accept_project_suggestion: bool = False  # take the project proposed from the person's history
    confirm_match: bool = False


class AliasCreate(BaseModel):
    alias: str = Field(min_length=1, max_length=500)
    level4_code: str = Field(min_length=1, max_length=20)
    person_name: str = Field(min_length=1, max_length=500)


class AliasRead(ORM):
    id: uuid.UUID
    alias_norm: str
    level4_code: str
    person_name: str


class VoiceResult(BaseModel):
    batch: BatchRead
    added_text: str


class JobEvent(ORM):
    seq: int
    level: str
    message: str
    detail: dict = {}
    created_at: datetime


class JobState(BaseModel):
    batch_id: uuid.UUID
    job_type: str | None = None
    job_state: str | None = None
    progress: int = 0
    stage: str | None = None
    cancel_requested: bool = False
    status: str
    last_run: dict | None = None
    events: list[JobEvent] = []


class ExportCheck(BaseModel):
    line_count: int
    debit_total: Decimal
    credit_total: Decimal
    balanced: bool


class ExpenseMoeinRead(ORM):
    sl_code: str
    title: str
    short_label: str
    l5_kind: str
    enabled: bool


class ExpenseMoeinUpdate(BaseModel):
    short_label: str | None = None
    l5_kind: str | None = Field(default=None, pattern="^(person|equipment)$")
    enabled: bool | None = None
