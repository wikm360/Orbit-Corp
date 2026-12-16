import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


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


class BackupSyncStatusRead(BaseModel):
    latest_run: BackupSyncRunRead | None
    latest_successful_restore: BackupSyncRunRead | None

