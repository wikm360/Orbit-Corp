from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import require_admin
from app.features.db_connector.executor import data_freshness
from app.features.rahkaran_backup_sync.models import RahkaranBackupSyncRun
from app.features.rahkaran_backup_sync.schemas import BackupSyncConfigRead, BackupSyncRunRead, BackupSyncStatusRead

# Mirrors workers/rahkaran_backup_sync.py: a failed poll is retried after min(interval, 300 s); each interval has a 60 s floor.
RETRY_SECONDS = 300
OK_STATUSES = ("restored", "up_to_date", "no_backups")
OVERDUE_GRACE_SECONDS = 600


router = APIRouter(
    prefix="/admin/rahkaran-backups",
    tags=["rahkaran-backups"],
    dependencies=[Depends(require_admin)],
)


@router.get("/sync-runs", response_model=list[BackupSyncRunRead])
async def list_sync_runs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(RahkaranBackupSyncRun)
        .order_by(desc(RahkaranBackupSyncRun.started_at))
        .offset(offset)
        .limit(limit)
    )
    return result.scalars().all()


def build_config(settings: Settings) -> BackupSyncConfigRead:
    return BackupSyncConfigRead(
        enabled=settings.rahkaran_smb_sync_enabled,
        server=settings.rahkaran_smb_server,
        share=settings.rahkaran_smb_share,
        root=settings.rahkaran_smb_root,
        full_interval_seconds=max(60, settings.rahkaran_full_check_interval_seconds),
        diff_interval_seconds=max(60, settings.rahkaran_diff_check_interval_seconds),
        retry_interval_seconds=RETRY_SECONDS,
    )


def estimate_next_check(
    config: BackupSyncConfigRead, latest: RahkaranBackupSyncRun | None, now: datetime
) -> tuple[datetime | None, bool]:
    """(next poll time, overdue). A poll happens when FULL or DIFF is due, so the shorter interval is the cadence;
    after a failure the worker retries after min(interval, 5 min). Unknown while disabled or while a poll is running."""
    if not config.enabled or latest is None or latest.status == "running":
        return None, False
    cadence = min(config.full_interval_seconds, config.diff_interval_seconds)
    delay = cadence if latest.status in OK_STATUSES else min(cadence, config.retry_interval_seconds)
    next_at = latest.started_at + timedelta(seconds=delay)
    return next_at, now > next_at + timedelta(seconds=OVERDUE_GRACE_SECONDS)


@router.get("/sync-status", response_model=BackupSyncStatusRead)
async def get_sync_status(db: AsyncSession = Depends(get_db)):
    latest_result = await db.execute(
        select(RahkaranBackupSyncRun).order_by(desc(RahkaranBackupSyncRun.started_at)).limit(1)
    )
    restored_result = await db.execute(
        select(RahkaranBackupSyncRun)
        .where(RahkaranBackupSyncRun.restored_at.is_not(None))
        .order_by(desc(RahkaranBackupSyncRun.restored_at))
        .limit(1)
    )
    checked_result = await db.execute(
        select(RahkaranBackupSyncRun)
        .where(RahkaranBackupSyncRun.status.in_(OK_STATUSES))
        .order_by(desc(RahkaranBackupSyncRun.started_at))
        .limit(1)
    )
    latest = latest_result.scalar_one_or_none()
    config = build_config(get_settings())
    next_check_at, overdue = estimate_next_check(config, latest, datetime.now(timezone.utc))
    return {
        "latest_run": latest,
        "latest_successful_restore": restored_result.scalar_one_or_none(),
        "latest_successful_check": checked_result.scalar_one_or_none(),
        "config": config,
        "next_check_at": next_check_at,
        "overdue": overdue,
        "data_as_of": await data_freshness(),
    }
