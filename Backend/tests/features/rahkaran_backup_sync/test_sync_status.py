"""Status endpoint of the Rahkaran backup sync (admin panel card): schedule config, next-check estimate, overdue flag."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.security import create_access_token
from app.features.auth.models import User, UserRole
from app.features.rahkaran_backup_sync.models import RahkaranBackupSyncRun
from app.features.rahkaran_backup_sync.router import build_config, estimate_next_check


class _Settings:
    rahkaran_smb_sync_enabled = True
    rahkaran_smb_server = "10.0.0.5"
    rahkaran_smb_share = "share$"
    rahkaran_smb_root = "Root"
    rahkaran_full_check_interval_seconds = 86400
    rahkaran_diff_check_interval_seconds = 3600


def _run(status: str, started: datetime) -> RahkaranBackupSyncRun:
    return RahkaranBackupSyncRun(id=uuid.uuid4(), status=status, started_at=started)


NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def test_next_check_uses_the_shorter_interval_and_the_retry_after_a_failure():
    config = build_config(_Settings())
    assert config.full_interval_seconds == 86400 and config.retry_interval_seconds == 300
    ok_at = NOW - timedelta(minutes=10)
    assert estimate_next_check(config, _run("up_to_date", ok_at), NOW) == (ok_at + timedelta(hours=1), False)
    failed_at = NOW - timedelta(minutes=2)
    assert estimate_next_check(config, _run("failed", failed_at), NOW) == (failed_at + timedelta(minutes=5), False)


def test_overdue_only_after_the_grace_period_and_unknown_when_disabled_or_running():
    config = build_config(_Settings())
    assert estimate_next_check(config, _run("restored", NOW - timedelta(hours=1, minutes=9)), NOW)[1] is False
    assert estimate_next_check(config, _run("restored", NOW - timedelta(hours=1, minutes=11)), NOW)[1] is True
    assert estimate_next_check(config, _run("running", NOW - timedelta(hours=9)), NOW) == (None, False)
    assert estimate_next_check(config, None, NOW) == (None, False)
    disabled = build_config(type("S", (_Settings,), {"rahkaran_smb_sync_enabled": False}))
    assert estimate_next_check(disabled, _run("failed", NOW - timedelta(days=3)), NOW) == (None, False)


def test_intervals_have_the_workers_60_second_floor():
    config = build_config(type("S", (_Settings,), {"rahkaran_diff_check_interval_seconds": 5}))
    assert config.diff_interval_seconds == 60


async def _admin_headers(db_session, role=UserRole.ADMIN):
    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=role)
    db_session.add(user)
    await db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, role=user.role.value)}"}


@pytest.mark.asyncio
async def test_sync_status_requires_admin_and_reports_everything_the_card_shows(client, db_session, monkeypatch):
    async def fake_freshness():
        return {"آخرین تاریخ سند": "2026-12-12"}

    monkeypatch.setattr("app.features.rahkaran_backup_sync.router.data_freshness", fake_freshness)
    assert (await client.get("/api/v1/admin/rahkaran-backups/sync-status", headers=await _admin_headers(db_session, UserRole.USER))).status_code == 403

    started = datetime.now(timezone.utc) - timedelta(minutes=20)
    db_session.add(RahkaranBackupSyncRun(
        status="restored", started_at=started - timedelta(hours=3), restored_at=started - timedelta(hours=3),
        selected_full="X_FULL_20261218_220000.bak", backup_timestamp="20261218220000",
    ))
    db_session.add(RahkaranBackupSyncRun(status="failed", started_at=started, error_message="boom"))
    await db_session.commit()

    data = (await client.get("/api/v1/admin/rahkaran-backups/sync-status", headers=await _admin_headers(db_session))).json()
    assert data["latest_run"]["status"] == "failed"
    assert data["latest_successful_restore"]["backup_timestamp"] == "20261218220000"
    assert data["latest_successful_check"]["status"] == "restored"
    assert data["config"]["full_interval_seconds"] == 86400 and data["config"]["diff_interval_seconds"] == 3600
    assert "password" not in str(data["config"]).lower() and "username" not in str(data["config"]).lower()
    assert data["data_as_of"] == {"آخرین تاریخ سند": "2026-12-12"}
    assert "next_check_at" in data and isinstance(data["overdue"], bool)
