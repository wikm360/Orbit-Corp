"""Pydantic schemas of the daily-payments module.

Read schemas serialize Decimals as strings (repo-wide convention for money).
"""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BatchRead(ORM):
    id: uuid.UUID
    status: str
    filename: str
    input_total: Decimal
    file_total: Decimal | None = None
    warnings: list = []
    row_count: int = 0
    line_count: int = 0
    # background-job state of the batch (poll GET /{id}/job for the live log)
    job_type: str | None = None
    job_state: str | None = None
    job_progress: int = 0
    job_stage: str | None = None
    cancel_requested: bool = False
    last_run: dict | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime


class RowRead(ORM):
    id: uuid.UUID
    row_no: int
    sheet_name: str
    raw_name: str
    project_name: str
    voucher_date: str
    amount: Decimal
    deposited: Decimal | None = None
    level4_code: str | None = None
    matched_name: str | None = None
    match_source: str | None = None
    suggested_level4_code: str | None = None
    suggested_name: str | None = None
    sheba: str | None = None
    description: str | None = None
    flags: list = []
    confirmed: bool = False
    # Resolved level-5 code from dp_project_codes (preview convenience; the mapping table is the source of truth).
    project_code: str | None = None
    # Candidates (code + title) when the project is ambiguous/suggested — register the right one via
    # POST /settings/project-codes and re-run.
    project_candidates: list = []


class LineRead(ORM):
    id: uuid.UUID
    row_id: uuid.UUID
    line_no: int
    moein_code: str
    level4_code: str | None = None
    level5_code: str | None = None
    debit: Decimal
    description: str
    sheba: str | None = None
    flags: list = []
    decision_trace: dict = {}


class BatchDetail(BatchRead):
    rows: list[RowRead] = []
    lines: list[LineRead] = []


class BatchPage(BaseModel):
    items: list[BatchRead]
    total: int


class PreviewResponse(BaseModel):
    batch_id: uuid.UUID
    status: str
    rows: list[RowRead]


class RowUpdate(BaseModel):
    """Manual preview fixes: attach a level-4 code, edit sheba/description, confirm a fuzzy/LLM match."""

    level4_code: str | None = Field(default=None, max_length=20)
    matched_name: str | None = Field(default=None, max_length=500)
    sheba: str | None = Field(default=None, max_length=40)
    description: str | None = None
    # Accept the stored LLM suggestion as-is (or confirm an auto fuzzy/exact match) without retyping it.
    accept_suggestion: bool = False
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
    hit_count: int


class RunResult(BaseModel):
    batch_id: uuid.UUID
    status: str
    line_count: int
    debit_total: Decimal
    totals_match: bool


class ProjectCodeRead(ORM):
    id: uuid.UUID
    project_name_norm: str
    code: str
    enabled: bool
    source: str = "manual"
    matched_title: str | None = None


class ProjectCodeCreate(BaseModel):
    project_name: str = Field(min_length=1, max_length=500)
    code: str = Field(min_length=1, max_length=20)
    enabled: bool = True


class ProjectCodeUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    enabled: bool | None = None


class ExportCheck(BaseModel):
    """Control sums of the produced voucher file (must equal the parsed input total)."""

    line_count: int
    debit_total: Decimal
    input_total: Decimal
    totals_match: bool


class JobEvent(ORM):
    seq: int
    level: str
    message: str
    detail: dict = {}
    created_at: datetime


class JobState(BaseModel):
    """Live state of a preview/run background job + the incremental step log (`after_seq`)."""

    batch_id: uuid.UUID
    job_type: str | None = None  # preview | run (last job)
    job_state: str | None = None  # running | done | failed | cancelled
    progress: int = 0
    stage: str | None = None
    cancel_requested: bool = False
    status: str
    last_run: dict | None = None
    events: list[JobEvent] = []
