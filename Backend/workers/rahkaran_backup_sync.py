"""Poll the Rahkaran SMB share, copy complete backup files, and refresh SQL Server.

The FULL and DIFF schedules are independent. A differential backup is useful only
with the FULL whose DifferentialBaseLSN matches; refresh.py remains responsible
for validating and restoring that chain.
"""

import asyncio
import json
import logging
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

import smbclient
from sqlalchemy import update

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.features.rahkaran_backup_sync.models import RahkaranBackupSyncRun

logger = logging.getLogger("rahkaran_backup_sync")
NAME_RE = re.compile(r"_(FULL|DIFF)_(\d{8})_(\d{6})\.bak$", re.I)
REFRESH_SELECTED_RE = re.compile(r"selected FULL=(\S+)\s+DIFF=(\S+)")
REFRESH_NEW_RE = re.compile(r"done - the new data is live")
REFRESH_CURRENT_RE = re.compile(r"database is already up to date")
CHUNK_SIZE = 4 * 1024 * 1024


def _read_secret(value: str, file_path: str, name: str) -> str:
    if file_path:
        try:
            return Path(file_path).read_text(encoding="utf-8").rstrip("\r\n")
        except OSError as exc:
            raise RuntimeError(f"Cannot read {name} secret file") from exc
    return value


def _remote_path(settings, subdir: str, filename: str | None = None) -> str:
    parts = [settings.rahkaran_smb_share]
    parts.extend(part.strip("\\/") for part in (settings.rahkaran_smb_root, subdir) if part.strip("\\/"))
    if filename:
        parts.append(filename)
    return str(PureWindowsPath("\\\\" + settings.rahkaran_smb_server, *parts))


def _list_backups(remote_dir: str, kind: str) -> list[dict]:
    found = []
    for entry in smbclient.scandir(remote_dir):
        match = NAME_RE.search(entry.name)
        if not entry.is_file() or not match or match.group(1).upper() != kind:
            continue
        stat = entry.stat()
        if stat.st_size <= 0:
            continue
        found.append({
            "name": entry.name,
            "timestamp": match.group(2) + match.group(3),
            "size": stat.st_size,
            "mtime_ns": int(stat.st_mtime_ns),
        })
    return sorted(found, key=lambda item: (item["timestamp"], item["name"]))


def _copy_if_new(remote_dir: str, item: dict, local_dir: Path) -> dict | None:
    """Stream to a temporary file, re-stat the source, then atomically publish it."""
    local_dir.mkdir(parents=True, exist_ok=True)
    target = local_dir / item["name"]
    manifest = local_dir / (item["name"] + ".sync.json")
    if target.is_file() and manifest.is_file():
        try:
            previous = json.loads(manifest.read_text(encoding="utf-8"))
            if previous.get("size") == item["size"] and previous.get("mtime_ns") == item["mtime_ns"]:
                return None
        except (OSError, ValueError, TypeError):
            pass

    remote_file = _remote_path_from_dir(remote_dir, item["name"])
    partial = target.with_name(target.name + ".part")
    try:
        with smbclient.open_file(remote_file, mode="rb") as source, partial.open("wb") as destination:
            shutil.copyfileobj(source, destination, length=CHUNK_SIZE)
            destination.flush()
            os.fsync(destination.fileno())
        after = smbclient.stat(remote_file)
        if int(after.st_size) != item["size"] or int(after.st_mtime_ns) != item["mtime_ns"]:
            raise RuntimeError(f"Source changed during transfer: {item['name']}")
        if partial.stat().st_size != item["size"]:
            raise RuntimeError(f"Transferred size mismatch: {item['name']}")
        os.replace(partial, target)
        temporary_manifest = manifest.with_suffix(manifest.suffix + ".part")
        temporary_manifest.write_text(
            json.dumps({"size": item["size"], "mtime_ns": item["mtime_ns"]}), encoding="utf-8"
        )
        os.replace(temporary_manifest, manifest)
        return {"name": item["name"], "size_bytes": item["size"]}
    finally:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove partial backup %s", partial.name)


def _remote_path_from_dir(remote_dir: str, filename: str) -> str:
    return str(PureWindowsPath(remote_dir) / filename)


def sync_due_types(settings, due_full: bool, due_diff: bool, username: str, password: str) -> dict:
    """Copy only the newest FULL and the DIFF candidates newer than that FULL."""
    smbclient.register_session(
        settings.rahkaran_smb_server,
        username=username,
        password=password,
        connection_timeout=settings.rahkaran_smb_timeout_seconds,
    )
    full_dir = _remote_path(settings, settings.rahkaran_smb_full_dir)
    diff_dir = _remote_path(settings, settings.rahkaran_smb_diff_dir)
    fulls = _list_backups(full_dir, "FULL")
    diffs = _list_backups(diff_dir, "DIFF")
    latest_full = fulls[-1] if fulls else None
    candidate_diffs = [d for d in diffs if latest_full and d["timestamp"] > latest_full["timestamp"]]
    downloaded = []
    copy_errors = []

    local_root = Path(settings.rahkaran_backup_local_dir)
    local_full = local_root / settings.rahkaran_smb_full_dir / latest_full["name"] if latest_full else None
    # A new FULL is also copied during a DIFF poll if needed to form a valid chain.
    if latest_full and (due_full or not local_full.is_file()):
        try:
            saved = _copy_if_new(full_dir, latest_full, local_root / settings.rahkaran_smb_full_dir)
            if saved:
                downloaded.append(saved)
        except Exception as exc:
            copy_errors.append(f"{latest_full['name']}: {exc}")
    if due_diff and latest_full and not copy_errors:
        for item in candidate_diffs:
            try:
                saved = _copy_if_new(diff_dir, item, local_root / settings.rahkaran_smb_diff_dir)
                if saved:
                    downloaded.append(saved)
            except Exception as exc:
                copy_errors.append(f"{item['name']}: {exc}")
    return {
        "latest_full": latest_full["name"] if latest_full else None,
        "latest_diff": candidate_diffs[-1]["name"] if candidate_diffs else None,
        "downloaded": downloaded,
        "copy_errors": copy_errors,
    }


def _prune_local_backups(settings, selected_full: str | None) -> None:
    """Keep the active FULL chain and one previous FULL for local rollback/debugging."""
    if not selected_full:
        return
    root = Path(settings.rahkaran_backup_local_dir)
    selected_match = NAME_RE.search(selected_full)
    if not selected_match:
        return
    selected_ts = selected_match.group(2) + selected_match.group(3)
    full_dir = root / settings.rahkaran_smb_full_dir
    full_items = []
    if full_dir.is_dir():
        for path in full_dir.iterdir():
            match = NAME_RE.search(path.name)
            if path.is_file() and match and match.group(1).upper() == "FULL":
                full_items.append((match.group(2) + match.group(3), path))
    for _timestamp, path in sorted(full_items, reverse=True)[2:]:
        path.unlink(missing_ok=True)
        path.with_name(path.name + ".sync.json").unlink(missing_ok=True)
    diff_dir = root / settings.rahkaran_smb_diff_dir
    if diff_dir.is_dir():
        for path in diff_dir.iterdir():
            match = NAME_RE.search(path.name)
            if path.is_file() and match and match.group(1).upper() == "DIFF":
                diff_ts = match.group(2) + match.group(3)
                if diff_ts <= selected_ts:
                    path.unlink(missing_ok=True)
                    path.with_name(path.name + ".sync.json").unlink(missing_ok=True)


async def _run_refresh() -> tuple[int, str]:
    env = dict(os.environ)
    if env.get("RAHKARAN_SA_PASSWORD_FILE"):
        env["RAHKARAN_SA_PASSWORD"] = _read_secret("", env["RAHKARAN_SA_PASSWORD_FILE"], "SQL Server")
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "sql/rahkaran/refresh.py",
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    chunks = []
    while True:
        line = await proc.stdout.readline()
        if not line:
            break
        decoded = line.decode("utf-8", errors="replace").rstrip()
        logger.info("refresh: %s", decoded)
        chunks.append(decoded)
    return await proc.wait(), "\n".join(chunks)


def _redact_error(message: str, username: str, password: str) -> str:
    for secret in (password, username):
        if secret:
            message = message.replace(secret, "[redacted]")
    return message[-4000:]


def _selected_backup_timestamp(full: str | None, diff: str | None) -> str | None:
    match = NAME_RE.search(diff or full or "")
    return match.group(2) + match.group(3) if match else None


def _has_local_full(settings) -> bool:
    root = Path(settings.rahkaran_backup_local_dir)
    return any(
        path.is_file() and (match := NAME_RE.search(path.name)) and match.group(1).upper() == "FULL"
        for path in root.rglob("*.bak")
    )


async def _create_run(started_at: datetime) -> RahkaranBackupSyncRun:
    async with async_session_factory() as session:
        row = RahkaranBackupSyncRun(status="running", started_at=started_at)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row


async def _finish_run(run_id, *, status: str, started_at: datetime, discovered_full=None,
                      discovered_diff=None, selected_full=None, selected_diff=None,
                      backup_timestamp=None, downloaded=None, error_message=None, restored=False) -> None:
    finished_at = datetime.now(timezone.utc)
    duration_ms = max(0, int((finished_at - started_at).total_seconds() * 1000))
    async with async_session_factory() as session:
        row = await session.get(RahkaranBackupSyncRun, run_id)
        if row is None:
            return
        row.status = status
        row.finished_at = finished_at
        row.duration_ms = duration_ms
        row.discovered_full = discovered_full
        row.discovered_diff = discovered_diff
        row.selected_full = selected_full
        row.selected_diff = selected_diff
        row.backup_timestamp = backup_timestamp
        row.downloaded_files = downloaded or []
        row.error_message = error_message
        row.restored_at = finished_at if restored else None
        await session.commit()


async def run_once(settings, *, due_full: bool, due_diff: bool) -> bool:
    """Do one poll. Returns true when it completed without an operational error."""
    started_at = datetime.now(timezone.utc)
    run = await _create_run(started_at)
    username = password = ""
    full_name = diff_name = selected_full = selected_diff = None
    downloaded = []
    try:
        username = _read_secret(settings.rahkaran_smb_username, settings.rahkaran_smb_username_file, "SMB username")
        password = _read_secret(settings.rahkaran_smb_password, settings.rahkaran_smb_password_file, "SMB password")
        if not username or not password:
            raise RuntimeError("SMB username/password are required when RAHKARAN_SMB_SYNC_ENABLED=true")
        result = await asyncio.to_thread(sync_due_types, settings, due_full, due_diff, username, password)
        full_name, diff_name, downloaded = result["latest_full"], result["latest_diff"], result["downloaded"]
        copy_errors = result["copy_errors"]
        has_local_full = _has_local_full(settings)
        if not full_name and not has_local_full:
            await _finish_run(run.id, status="no_backups", started_at=started_at,
                              downloaded=downloaded)
            logger.info("No FULL backups found on SMB share")
            return True

        if not downloaded and not has_local_full:
            if copy_errors:
                raise RuntimeError("Backup transfer failed: " + "; ".join(copy_errors))
            await _finish_run(run.id, status="up_to_date", started_at=started_at,
                              discovered_full=full_name, discovered_diff=diff_name)
            logger.info("No new backup files to copy")
            return True

        return_code, output = await _run_refresh()
        match = REFRESH_SELECTED_RE.search(output)
        if match:
            selected_full, selected_diff = match.groups()
            if selected_diff == "(none)":
                selected_diff = None
        if return_code:
            raise RuntimeError(f"refresh.py exited {return_code}: {output}")
        restored = bool(REFRESH_NEW_RE.search(output))
        current = bool(REFRESH_CURRENT_RE.search(output))
        if not restored and not current:
            raise RuntimeError(f"refresh.py did not confirm the selected backup: {output}")
        await _finish_run(
            run.id,
            status="restored" if restored else "up_to_date",
            started_at=started_at,
            discovered_full=full_name,
            discovered_diff=diff_name,
            selected_full=selected_full,
            selected_diff=selected_diff,
            backup_timestamp=_selected_backup_timestamp(selected_full, selected_diff),
            downloaded=downloaded,
            error_message="; ".join(copy_errors) if copy_errors else None,
            restored=restored,
        )
        if restored or current:
            try:
                await asyncio.to_thread(_prune_local_backups, settings, selected_full)
            except Exception:
                logger.exception("Backup restore succeeded, but local backup pruning failed")
        return True
    except Exception as exc:
        message = _redact_error(str(exc), username, password)
        logger.error("Rahkaran backup sync attempt failed: %s", message)
        await _finish_run(
            run.id,
            status="failed",
            started_at=started_at,
            discovered_full=full_name,
            discovered_diff=diff_name,
            selected_full=selected_full,
            selected_diff=selected_diff,
            backup_timestamp=_selected_backup_timestamp(selected_full, selected_diff),
            downloaded=downloaded,
            error_message=message,
        )
        return False


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("smbprotocol").setLevel(logging.WARNING)
    settings = get_settings()
    async with async_session_factory() as session:
        await session.execute(
            update(RahkaranBackupSyncRun)
            .where(RahkaranBackupSyncRun.status == "running")
            .values(
                status="failed",
                finished_at=datetime.now(timezone.utc),
                error_message="Sync process stopped before this run completed",
            )
        )
        await session.commit()
    if not settings.rahkaran_smb_sync_enabled:
        logger.info("RAHKARAN_SMB_SYNC_ENABLED=false; worker is idle")
        while True:
            await asyncio.sleep(3600)

    full_interval = max(60, settings.rahkaran_full_check_interval_seconds)
    diff_interval = max(60, settings.rahkaran_diff_check_interval_seconds)
    now = time.monotonic()
    next_full = next_diff = now  # First check runs immediately.
    logger.info(
        "Starting SMB backup sync for \\\\%s\\%s\\%s (FULL every %ss, DIFF every %ss)",
        settings.rahkaran_smb_server,
        settings.rahkaran_smb_share,
        settings.rahkaran_smb_root,
        full_interval,
        diff_interval,
    )
    while True:
        now = time.monotonic()
        due_full, due_diff = now >= next_full, now >= next_diff
        ok = await run_once(settings, due_full=due_full, due_diff=due_diff)
        now = time.monotonic()
        if due_full:
            next_full = now + (full_interval if ok else min(full_interval, 300))
        if due_diff:
            next_diff = now + (diff_interval if ok else min(diff_interval, 300))
        await asyncio.sleep(max(5, min(next_full, next_diff) - time.monotonic()))


if __name__ == "__main__":
    asyncio.run(main())
