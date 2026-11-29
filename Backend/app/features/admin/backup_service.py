import asyncio
import contextlib
import datetime
import gzip
import logging
import os
import queue
import shutil
import subprocess
import threading
import tempfile
import time
import uuid
import json
from pathlib import Path
from typing import Optional, Tuple

from redis import Redis

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.exceptions import BadRequestError, InternalServerError
import app.core.model_registry  # noqa: F401 - ensures all models are registered on Base.metadata

logger = logging.getLogger(__name__)
_settings = get_settings()
_backup_redis = Redis.from_url(_settings.redis_url, decode_responses=True)
_BACKUP_STATE_PREFIX = "admin:database-backup:"
_BACKUP_STATE_TTL_SECONDS = 24 * 60 * 60
_backup_tasks: dict[str, asyncio.Task] = {}


def _backup_state_key(job_id: str) -> str:
    return f"{_BACKUP_STATE_PREFIX}{job_id}"


def _write_backup_state(job_id: str, state: dict) -> None:
    _backup_redis.delete(_backup_state_key(job_id))
    _update_backup_state(job_id, **state)
    _backup_redis.expire(_backup_state_key(job_id), _BACKUP_STATE_TTL_SECONDS)


def _read_backup_state(job_id: str) -> dict | None:
    raw_state = _backup_redis.hgetall(_backup_state_key(job_id))
    if not raw_state:
        return None
    state = {}
    for key, value in raw_state.items():
        try:
            state[key] = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            state[key] = value
    return state


def _update_backup_state(job_id: str, **updates) -> dict:
    encoded = {key: json.dumps(value, ensure_ascii=False) for key, value in updates.items()}
    pipe = _backup_redis.pipeline(transaction=True)
    pipe.hset(_backup_state_key(job_id), mapping=encoded)
    pipe.expire(_backup_state_key(job_id), _BACKUP_STATE_TTL_SECONDS)
    pipe.execute()
    return _read_backup_state(job_id) or {}


async def start_database_backup() -> dict:
    """Start a background dump and return its pollable job id immediately."""
    job_id = str(uuid.uuid4())
    settings = get_settings()
    backup_dir = Path(settings.database_backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    filename = f"orbit_backup_{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}_{job_id[:8]}.dump"
    output_path = str(backup_dir / filename)
    _write_backup_state(job_id, {
        "id": job_id,
        "status": "queued",
        "phase": "queued",
        "current_activity": "در صف آماده‌سازی بکاپ",
        "logs": [],
        "bytes_written": 0,
        "elapsed_seconds": 0,
        "started_at": time.time(),
        "filename": filename,
        "output_path": output_path,
    })
    task = asyncio.create_task(_generate_database_backup(job_id, output_path))
    _backup_tasks[job_id] = task
    task.add_done_callback(lambda _task, key=job_id: _backup_tasks.pop(key, None))
    return {"id": job_id, "status": "queued"}


async def _generate_database_backup(job_id: str, output_path: str) -> None:
    _update_backup_state(job_id, status="running", phase="dumping", current_activity="اتصال به پایگاه داده")
    monitor_task = asyncio.create_task(_monitor_backup_copy_progress(job_id))
    try:
        await asyncio.to_thread(_run_dump_with_progress, job_id, output_path)
        state = _read_backup_state(job_id) or {}
        _update_backup_state(
            job_id,
            status="completed",
            phase="completed",
            current_activity="بکاپ آمادهٔ دانلود است",
            bytes_written=os.path.getsize(output_path),
            elapsed_seconds=round(time.time() - state.get("started_at", time.time()), 1),
            completed_at=time.time(),
            server_path=output_path,
        )
        logger.info(
            "Database backup job %s completed: %s bytes at %s",
            job_id,
            os.path.getsize(output_path),
            output_path,
        )
    except Exception as exc:
        logger.exception("Failed to export database backup job %s: %s", job_id, exc)
        _update_backup_state(
            job_id,
            status="failed",
            phase="failed",
            current_activity="ساخت بکاپ ناموفق بود",
            error=str(exc),
            completed_at=time.time(),
        )
        if os.path.exists(output_path):
            os.unlink(output_path)
    finally:
        monitor_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await monitor_task


async def _monitor_backup_copy_progress(job_id: str) -> None:
    """Read PostgreSQL's per-table COPY counters while pg_dump streams table data."""
    previous_table = None
    previous_rows = 0
    previous_at = 0.0
    try:
        while True:
            async with engine.connect() as conn:
                result = await conn.execute(text(
                    "SELECT n.nspname || '.' || c.relname AS table_name, "
                    "p.tuples_processed, GREATEST(c.reltuples, 0)::bigint AS estimated_rows "
                    "FROM pg_stat_progress_copy p "
                    "JOIN pg_stat_activity a ON a.pid = p.pid "
                    "LEFT JOIN pg_class c ON c.oid = p.relid "
                    "LEFT JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE a.application_name = 'pg_dump' AND p.command = 'COPY TO' "
                    "ORDER BY p.pid LIMIT 1"
                ))
                row = result.mappings().first()
            if row and row["table_name"]:
                now = time.time()
                processed = int(row["tuples_processed"] or 0)
                estimated = int(row["estimated_rows"] or 0)
                rate = (processed - previous_rows) / (now - previous_at) if row["table_name"] == previous_table and now > previous_at else 0
                remaining = max(0, int((estimated - processed) / rate)) if rate > 0 and estimated > processed else None
                percent = min(100, round(processed * 100 / estimated)) if estimated > 0 else None
                _update_backup_state(
                    job_id,
                    current_table=row["table_name"],
                    table_rows_processed=processed,
                    table_rows_estimated=estimated or None,
                    table_progress_percent=percent,
                    estimated_table_remaining_seconds=remaining,
                )
                previous_table, previous_rows, previous_at = row["table_name"], processed, now
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.debug("Could not read pg_dump COPY progress for job %s", job_id, exc_info=True)


def _run_dump_with_progress(job_id: str, output_path: str) -> None:
    params = _get_postgres_params()
    env = os.environ.copy()
    if params["password"]:
        env["PGPASSWORD"] = params["password"]

    pg_dump_bin = shutil.which("pg_dump")
    if not pg_dump_bin:
        raise RuntimeError("pg_dump executable was not found in the backend image")

    cmd = [
        pg_dump_bin,
        "-h", params["host"],
        "-p", params["port"],
        "-U", params["user"],
        "-d", params["dbname"],
        "-Fc",
        "--verbose",
        "-f", output_path,
    ]
    file_fd = os.open(output_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o640)
    os.close(file_fd)
    os.chmod(output_path, 0o640)
    process = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, bufsize=1)
    output_lines: queue.Queue[str | None] = queue.Queue()

    def _read_stderr() -> None:
        assert process.stderr is not None
        for line in process.stderr:
            output_lines.put(line.rstrip())
        output_lines.put(None)

    reader = threading.Thread(target=_read_stderr, daemon=True)
    reader.start()
    recent_logs: list[str] = []
    stderr_finished = False
    started_at = time.time()

    while process.poll() is None or not stderr_finished:
        try:
            line = output_lines.get(timeout=1)
            if line is None:
                stderr_finished = True
            elif line:
                recent_logs.append(line)
                recent_logs = recent_logs[-20:]
                _update_backup_state(job_id, current_activity=line, logs=recent_logs)
        except queue.Empty:
            pass

        written = os.path.getsize(output_path) if os.path.exists(output_path) else 0
        _update_backup_state(
            job_id,
            bytes_written=written,
            elapsed_seconds=round(time.time() - started_at, 1),
            logs=recent_logs,
        )

    return_code = process.wait()
    if return_code != 0:
        raise RuntimeError("pg_dump failed: " + "\n".join(recent_logs[-10:]))


def get_database_backup_status(job_id: str) -> dict | None:
    state = _read_backup_state(job_id)
    if state is None:
        return None
    response = {key: value for key, value in state.items() if key not in {"output_path", "started_at"}}
    if state.get("output_path"):
        response["server_path"] = state["output_path"]
    return response


def get_database_backup_file(job_id: str) -> tuple[str, str] | None:
    state = _read_backup_state(job_id)
    if not state or state.get("status") != "completed":
        return None
    path = state.get("output_path")
    if not path or not os.path.isfile(path):
        return None
    return path, state["filename"]


def _get_postgres_params() -> dict:
    settings = get_settings()
    url = make_url(settings.database_url)
    return {
        "host": url.host or "localhost",
        "port": str(url.port or 5432),
        "user": url.username or "postgres",
        "password": url.password or "",
        "dbname": url.database or "org_rag",
    }


def _find_postgres_docker_container() -> Optional[str]:
    """Find a running postgres container that can provide matching client tools."""
    try:
        res = subprocess.run(
            ["docker", "ps", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            containers = [c.strip() for c in res.stdout.split() if "postgres" in c.lower()]
            if containers:
                return containers[0]
    except Exception as exc:
        logger.debug("Could not inspect docker containers: %s", exc)
    return None


async def export_database_backup() -> Tuple[str, str]:
    """
    Exports a full PostgreSQL dump in custom format (-Fc).
    Returns (temp_file_path, download_filename).
    The caller is responsible for cleaning up the temp file after download.
    """
    params = _get_postgres_params()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"orbit_backup_{now_str}.dump"

    with tempfile.NamedTemporaryFile(suffix=".dump", delete=False) as tmp_f:
        tmp_path = tmp_f.name

    def _run_dump():
        # Use the server container's client when available so pg_dump matches
        # the running PostgreSQL major version. A host client may be older.
        container = _find_postgres_docker_container()
        if container:
            cmd = [
                "docker", "exec",
                "-e", f"PGPASSWORD={params['password']}",
                container,
                "pg_dump",
                "-U", params["user"],
                "-d", params["dbname"],
                "-Fc",
            ]
            with open(tmp_path, "wb") as out_f:
                res = subprocess.run(cmd, stdout=out_f, stderr=subprocess.PIPE, text=False)
            if res.returncode != 0:
                err_msg = res.stderr.decode("utf-8", errors="replace")
                raise RuntimeError(f"pg_dump via docker failed: {err_msg}")
            return

        pg_dump_bin = shutil.which("pg_dump")
        if pg_dump_bin:
            cmd = [
                pg_dump_bin,
                "-h", params["host"],
                "-p", params["port"],
                "-U", params["user"],
                "-d", params["dbname"],
                "-Fc",
                "-f", tmp_path,
            ]
            env = os.environ.copy()
            if params["password"]:
                env["PGPASSWORD"] = params["password"]
            res = subprocess.run(cmd, env=env, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"pg_dump failed: {res.stderr}")
        else:
            raise RuntimeError(
                "ابزار pg_dump بر روی سیستم یافت نشد و کانتینر Postgres داکر نیز در دسترس نیست."
            )

    try:
        await asyncio.to_thread(_run_dump)
    except Exception as exc:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        logger.exception("Failed to export database backup: %s", exc)
        raise InternalServerError(f"خطا در ایجاد بکاپ از پایگاه داده: {exc}")

    return tmp_path, filename


async def import_database_backup(uploaded_file_path: str) -> dict:
    """
    Restores the database from an uploaded backup file (.dump, .sql, or .sql.gz).
    After restoring:
    1. Base.metadata.create_all is executed to ensure any tables missing in the dump are created.
    2. Alembic upgrade head is executed to apply latest migrations.
    """
    if not os.path.exists(uploaded_file_path) or os.path.getsize(uploaded_file_path) == 0:
        raise BadRequestError("فایل ارسالی خالی یا نامعتبر است.")

    with open(uploaded_file_path, "rb") as f:
        header = f.read(16)

    is_custom_dump = header.startswith(b"PGDMP")
    is_gzip = header.startswith(b"\x1f\x8b")

    decompressed_path: Optional[str] = None
    if is_gzip and not is_custom_dump:
        # Gzipped SQL
        with tempfile.NamedTemporaryFile(suffix=".sql", delete=False) as decomp_f:
            decompressed_path = decomp_f.name
        with gzip.open(uploaded_file_path, "rb") as gz_in, open(decompressed_path, "wb") as sql_out:
            shutil.copyfileobj(gz_in, sql_out)
        restore_source = decompressed_path
    else:
        restore_source = uploaded_file_path

    params = _get_postgres_params()

    # 1. Terminate other active connections so DROP/RESTORE is not blocked
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) "
                    "FROM pg_stat_activity "
                    "WHERE datname = current_database() AND pid <> pg_backend_pid()"
                )
            )
    except Exception as exc:
        logger.warning("Could not terminate active connections prior to restore: %s", exc)

    # Dispose connection pools so the app creates fresh connections to restored tables
    await engine.dispose()

    # 2. Run restore
    def _run_restore():
        pg_restore_bin = shutil.which("pg_restore")
        psql_bin = shutil.which("psql")
        container = _find_postgres_docker_container()

        if is_custom_dump:
            if pg_restore_bin:
                cmd = [
                    pg_restore_bin,
                    "-h", params["host"],
                    "-p", params["port"],
                    "-U", params["user"],
                    "-d", params["dbname"],
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--no-privileges",
                    restore_source,
                ]
                env = os.environ.copy()
                if params["password"]:
                    env["PGPASSWORD"] = params["password"]
                res = subprocess.run(cmd, env=env, capture_output=True, text=True)
                # pg_restore exit code 1 with warnings (e.g., DROP TABLE on missing table) is acceptable
                if res.returncode not in (0, 1):
                    raise RuntimeError(f"pg_restore failed (code {res.returncode}): {res.stderr}")
            elif container:
                cmd = [
                    "docker", "exec", "-i",
                    "-e", f"PGPASSWORD={params['password']}",
                    container,
                    "pg_restore",
                    "-U", params["user"],
                    "-d", params["dbname"],
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--no-privileges",
                ]
                with open(restore_source, "rb") as dump_in:
                    res = subprocess.run(cmd, stdin=dump_in, capture_output=True, text=True)
                if res.returncode not in (0, 1):
                    raise RuntimeError(f"pg_restore via docker failed (code {res.returncode}): {res.stderr}")
            else:
                raise RuntimeError("ابزار pg_restore یافت نشد و کانتینر داکر نیز در دسترس نیست.")
        else:
            # Plain SQL
            if psql_bin:
                cmd = [
                    psql_bin,
                    "-h", params["host"],
                    "-p", params["port"],
                    "-U", params["user"],
                    "-d", params["dbname"],
                ]
                env = os.environ.copy()
                if params["password"]:
                    env["PGPASSWORD"] = params["password"]
                with open(restore_source, "rb") as sql_in:
                    res = subprocess.run(cmd, stdin=sql_in, env=env, capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(f"psql restore failed: {res.stderr}")
            elif container:
                cmd = [
                    "docker", "exec", "-i",
                    "-e", f"PGPASSWORD={params['password']}",
                    container,
                    "psql",
                    "-U", params["user"],
                    "-d", params["dbname"],
                ]
                with open(restore_source, "rb") as sql_in:
                    res = subprocess.run(cmd, stdin=sql_in, capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(f"psql via docker failed: {res.stderr}")
            else:
                raise RuntimeError("ابزار psql یافت نشد و کانتینر داکر نیز در دسترس نیست.")

    try:
        await asyncio.to_thread(_run_restore)
    except Exception as exc:
        logger.exception("Failed to restore backup: %s", exc)
        raise InternalServerError(f"خطا در بازیابی بکاپ: {exc}")
    finally:
        if decompressed_path and os.path.exists(decompressed_path):
            os.unlink(decompressed_path)

    # 3. Post-restore alignment:
    # A) Ensure any tables from the codebase missing in the dump (e.g. ocr_cache, document_chunks) are created
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:
        logger.warning("Could not execute Base.metadata.create_all post-restore: %s", exc)

    # B) Run Alembic upgrade head to ensure migrations are at latest version
    def _run_alembic_upgrade():
        try:
            root_dir = Path(__file__).resolve().parents[3]
            ini_path = root_dir / "alembic.ini"
            if ini_path.exists():
                cfg = AlembicConfig(str(ini_path))
                alembic_command.upgrade(cfg, "head")
        except Exception as exc:
            logger.warning("Alembic upgrade head post-restore warning: %s", exc)

    await asyncio.to_thread(_run_alembic_upgrade)

    # Dispose connections once more to refresh state
    await engine.dispose()

    return {
        "status": "ok",
        "message": "پایگاه داده با موفقیت بازیابی شد و ساختار جداول با نسخه فعلی سیستم همگام گردید.",
    }
