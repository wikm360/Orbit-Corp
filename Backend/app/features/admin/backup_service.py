import asyncio
import datetime
import gzip
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.exceptions import BadRequestError, InternalServerError
import app.core.model_registry  # noqa: F401 - ensures all models are registered on Base.metadata

logger = logging.getLogger(__name__)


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
    """Finds a running postgres container if host lacks local postgres-client CLI."""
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
