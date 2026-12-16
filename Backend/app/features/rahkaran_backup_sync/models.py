import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RahkaranBackupSyncRun(Base):
    """One attempt to discover, copy, and optionally restore Rahkaran backups."""

    __tablename__ = "rahkaran_backup_sync_runs"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discovered_full: Mapped[str | None] = mapped_column(String(512), nullable=True)
    discovered_diff: Mapped[str | None] = mapped_column(String(512), nullable=True)
    selected_full: Mapped[str | None] = mapped_column(String(512), nullable=True)
    selected_diff: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Timestamp encoded by the selected backup filename (YYYYMMDDHHMMSS, source local time).
    backup_timestamp: Mapped[str | None] = mapped_column(String(14), nullable=True)
    downloaded_files: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Set only when refresh.py confirms that a new set was swapped into production.
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

