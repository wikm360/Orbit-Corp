import asyncio
import logging
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core import model_registry  # noqa: F401 - registers all models on Base.metadata
from app.core.config import get_settings
from app.core.request_logging import RequestResponseLoggingMiddleware, configure_request_logger
from app.features.access_control.router import router as teams_router
from app.features.admin.panel import setup_admin_panel
from app.features.admin.router import inspector_router, router as admin_router
from app.features.auth.router import router as auth_router
from app.features.budget_dashboard.router import router as budget_dashboard_router
from app.features.project_dashboard.router import router as project_dashboard_router
from app.features.branding.router import admin_router as branding_admin_router, public_router as branding_public_router
from app.features.chat import turns as chat_turns
from app.features.chat.router import router as chat_router
from app.features.db_connector.router import router as accounting_db_router
from app.features.documents.router import router as documents_router
from app.features.memory.router import router as memory_router
from app.features.projects.router import router as projects_router
from app.features.rahkaran_backup_sync.router import router as rahkaran_backup_sync_router
from app.features.user_management.router import router as user_management_router
from app.features.technical_office.router import router as technical_office_router

# Configure root/app logging so agent loop steps, RAG queries, and tool calls appear in docker compose logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
    force=True,
)
logging.getLogger("app").setLevel(logging.INFO)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)
settings = get_settings()

# Starlette spools every multipart upload bigger than 1MB to a temp file. In production /tmp is a tmpfs (RAM, counted in
# the container's memory limit), so a 150MB drawing or a folder upload would eat memory: spool on the uploads volume instead.
_upload_tmp = Path(settings.upload_dir) / "tmp"
try:
    _upload_tmp.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(_upload_tmp)
except OSError as exc:  # read-only or missing volume: keep the system default
    logger.warning("Cannot use %s for upload spooling (%s); using the default temp dir.", _upload_tmp, exc)


async def _auto_sync_schema_hints() -> None:
    try:
        from app.core.database import async_session_factory
        from app.features.db_connector.hints import ingest_hints

        logger.info("Checking schema hints status...")
        async with async_session_factory() as session:
            stats = await ingest_hints(session)
            logger.info("Schema hints sync completed: %s", stats)
    except Exception as exc:
        logger.warning("Automatic schema hints sync skipped or failed: %s", exc)


async def _fail_orphaned_turns() -> None:
    """Assistant replies left `generating` by a previous process (restart/crash) can never finish: mark them failed."""
    try:
        from datetime import timedelta

        from app.core.database import async_session_factory

        async with async_session_factory() as session:
            await chat_turns.fail_stale_turns(session, older_than=timedelta(seconds=20))
    except Exception as exc:  # e.g. migrations not applied yet; never block startup
        logger.warning("Orphaned chat turn sweep skipped: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.rahkaran_db_enabled:
        asyncio.create_task(_auto_sync_schema_hints())
    await _fail_orphaned_turns()
    yield
    await chat_turns.shutdown()


docs_url = "/docs" if settings.environment != "production" else None
redoc_url = "/redoc" if settings.environment != "production" else None
openapi_url = f"{settings.api_prefix}/openapi.json" if settings.environment != "production" else None

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
    docs_url=docs_url,
    redoc_url=redoc_url,
    openapi_url=openapi_url,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # A cross-origin page (dev: frontend :3000 → API :8000) can only read these response headers if they are exposed:
    # the voucher downloads put their file name and control sums there (daily payments / daily expenses).
    expose_headers=["Content-Disposition", "X-Line-Count", "X-Debit-Total", "X-Credit-Total", "X-Totals-Match", "X-Balanced"],
)


@app.middleware("http")
async def handle_proxy_headers_and_redirects(request: Request, call_next):
    forwarded_proto = request.headers.get("x-forwarded-proto")
    if forwarded_proto:
        request.scope["scheme"] = forwarded_proto.lower()

    response: Response = await call_next(request)

    if response.status_code in (301, 302, 303, 307, 308):
        location = response.headers.get("location")
        if location and location.startswith("http://") and (
            forwarded_proto == "https" or request.scope.get("scheme") == "https"
        ):
            response.headers["location"] = "https://" + location[7:]

    return response

if settings.request_logging_enabled:
    configure_request_logger()
    app.add_middleware(
        RequestResponseLoggingMiddleware,
        max_body_bytes=settings.request_log_body_limit_bytes,
    )

app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(teams_router, prefix=settings.api_prefix)
app.include_router(projects_router, prefix=settings.api_prefix)
app.include_router(documents_router, prefix=settings.api_prefix)
app.include_router(memory_router, prefix=settings.api_prefix)
app.include_router(chat_router, prefix=settings.api_prefix)
app.include_router(accounting_db_router, prefix=settings.api_prefix)
app.include_router(budget_dashboard_router, prefix=settings.api_prefix)
app.include_router(project_dashboard_router, prefix=settings.api_prefix)
app.include_router(branding_public_router, prefix=settings.api_prefix)
app.include_router(branding_admin_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(user_management_router, prefix=settings.api_prefix)
app.include_router(inspector_router, prefix=settings.api_prefix)
app.include_router(rahkaran_backup_sync_router, prefix=settings.api_prefix)
if settings.volume_report_enabled:
    from app.features.volume_report.router import router as volume_report_router

    app.include_router(volume_report_router, prefix=settings.api_prefix)
if settings.data_lab_enabled:
    from app.features.data_lab.router import router as data_lab_router

    app.include_router(data_lab_router, prefix=settings.api_prefix)
if settings.technical_office_enabled:
    app.include_router(technical_office_router, prefix=settings.api_prefix)
if settings.commerce_enabled:
    from app.features.commerce.router import router as commerce_router

    app.include_router(commerce_router, prefix=settings.api_prefix)
if settings.daily_payments_enabled:
    from app.features.daily_payments.router import router as daily_payments_router

    app.include_router(daily_payments_router, prefix=settings.api_prefix)
if settings.daily_expenses_enabled:
    from app.features.daily_expenses.router import router as daily_expenses_router

    app.include_router(daily_expenses_router, prefix=settings.api_prefix)

setup_admin_panel(app)


@app.get("/health")
async def health():
    return {"status": "ok"}
