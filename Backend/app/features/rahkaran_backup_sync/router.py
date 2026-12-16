from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_admin
from app.features.rahkaran_backup_sync.models import RahkaranBackupSyncRun
from app.features.rahkaran_backup_sync.schemas import BackupSyncRunRead, BackupSyncStatusRead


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
    return {
        "latest_run": latest_result.scalar_one_or_none(),
        "latest_successful_restore": restored_result.scalar_one_or_none(),
    }
