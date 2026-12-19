import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BackupSyncRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    discovered_full: str | None
    discovered_diff: str | None
    selected_full: str | None
    selected_diff: str | None
    backup_timestamp: str | None
    downloaded_files: list
    error_message: str | None
    restored_at: datetime | None


class BackupSyncConfigRead(BaseModel):
    """The poller's schedule and source (no credentials)."""

    enabled: bool
    server: str
    share: str
    root: str
    full_interval_seconds: int
    diff_interval_seconds: int
    retry_interval_seconds: int  # after a failed poll the worker retries sooner than the regular interval


class BackupSyncStatusRead(BaseModel):
    latest_run: BackupSyncRunRead | None
    latest_successful_restore: BackupSyncRunRead | None
    # Last poll that reached the share and finished without an operational error (restored / up_to_date / no_backups).
    latest_successful_check: BackupSyncRunRead | None = None
    config: BackupSyncConfigRead
    # Estimate: the worker's timer lives in its memory, so this is last poll + the interval that applies to it.
    next_check_at: datetime | None = None
    # True when the poller should have run by now but did not (stopped, stuck or crashing before it records a run).
    overdue: bool = False
    data_as_of: dict[str, str] = Field(default_factory=dict)  # what the live accounting DB reports (latest voucher date …)
