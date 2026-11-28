import logging
import uuid
from typing import Any

from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import engine, async_session_factory
from app.core.security import hash_password, verify_password

logger = logging.getLogger(__name__)


def setup_admin_panel(app: FastAPI) -> None:
    """Mounts SQLAdmin at /db-admin with session-based authentication."""
    try:
        from sqladmin import Admin, ModelView, BaseView, expose, action
        from sqladmin.authentication import AuthenticationBackend
    except ImportError:
        logger.warning("sqladmin not installed, skipping admin panel setup.")
        return

    from app.features.admin.ocr_inspector_template import OCR_INSPECTOR_HTML

    from app.features.access_control.models import Team, TeamMembership
    from app.features.auth.models import RefreshToken, User, UserRole
    from app.features.chat.models import Conversation, Message
    from app.features.db_connector.models import DbQueryLog, SchemaHint
    from app.features.documents.models import Document, DocumentChunk, OcrCache
    from app.features.memory.models import ProjectMemory
    from app.features.projects.models import Project, ProjectMembership

    settings = get_settings()

    class AdminAuth(AuthenticationBackend):
        async def login(self, request: Request) -> bool:
            form = await request.form()
            email = str(form.get("username", "")).strip()
            password = str(form.get("password", "")).strip()

            if not email or not password:
                return False

            async with async_session_factory() as db:
                result = await db.execute(select(User).where(User.email == email))
                user = result.scalar_one_or_none()
                if user is None:
                    return False
                if not verify_password(password, user.hashed_password):
                    return False
                if user.role not in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
                    return False

                request.session.update({
                    "user_id": str(user.id),
                    "user_email": user.email,
                    "user_role": user.role.value,
                })
                return True

        async def logout(self, request: Request) -> bool:
            request.session.clear()
            return True

        async def authenticate(self, request: Request) -> bool:
            user_id = request.session.get("user_id")
            user_role = request.session.get("user_role")
            if not user_id or not user_role:
                return False
            return user_role in (UserRole.SUPER_ADMIN.value, UserRole.ADMIN.value)

    authentication_backend = AdminAuth(secret_key=settings.jwt_secret_key)

    admin = Admin(
        app,
        engine,
        base_url="/db-admin",
        title="Orbit Database Admin",
        authentication_backend=authentication_backend,
    )

    # -------------------------------------------------------------------------
    # Model Views (using only verified attributes on each model)
    # -------------------------------------------------------------------------
    class UserAdmin(ModelView, model=User):
        name = "User"
        name_plural = "Users"
        icon = "fa-solid fa-users"
        column_list = [User.id, User.email, User.full_name, User.role, User.created_at]
        column_searchable_list = [User.email, User.full_name]
        column_sortable_list = [User.email, User.role, User.created_at]
        column_details_exclude_list = [User.hashed_password]
        form_excluded_columns = [User.team_memberships, User.created_at]

        async def on_model_change(self, data: dict, model: Any, is_created: bool, request: Request) -> None:
            if "hashed_password" in data and data["hashed_password"]:
                val = str(data["hashed_password"])
                if not (val.startswith("$2b$") or val.startswith("$2a$")):
                    data["hashed_password"] = hash_password(val)

    class RefreshTokenAdmin(ModelView, model=RefreshToken):
        name = "Refresh Token"
        name_plural = "Refresh Tokens"
        icon = "fa-solid fa-key"
        can_create = False
        can_edit = False
        column_list = [RefreshToken.id, RefreshToken.user_id, RefreshToken.expires_at, RefreshToken.created_at, RefreshToken.revoked_at]
        column_sortable_list = [RefreshToken.created_at, RefreshToken.expires_at]

    class TeamAdmin(ModelView, model=Team):
        name = "Team"
        name_plural = "Teams"
        icon = "fa-solid fa-people-group"
        column_list = [Team.id, Team.name, Team.created_by, Team.created_at]
        column_searchable_list = [Team.name]
        column_sortable_list = [Team.name, Team.created_at]
        form_excluded_columns = [Team.memberships, Team.created_at]

    class TeamMembershipAdmin(ModelView, model=TeamMembership):
        name = "Team Membership"
        name_plural = "Team Memberships"
        icon = "fa-solid fa-id-badge"
        column_list = [TeamMembership.id, TeamMembership.team_id, TeamMembership.user_id, TeamMembership.role, TeamMembership.created_at]
        column_sortable_list = [TeamMembership.role, TeamMembership.created_at]
        form_excluded_columns = [TeamMembership.created_at]

    class ProjectAdmin(ModelView, model=Project):
        name = "Project"
        name_plural = "Projects"
        icon = "fa-solid fa-diagram-project"
        column_list = [Project.id, Project.name, Project.team_id, Project.created_by, Project.created_at]
        column_searchable_list = [Project.name]
        column_sortable_list = [Project.name, Project.created_at]
        form_excluded_columns = [Project.memberships, Project.created_at]

    class ProjectMembershipAdmin(ModelView, model=ProjectMembership):
        name = "Project Membership"
        name_plural = "Project Memberships"
        icon = "fa-solid fa-user-check"
        column_list = [ProjectMembership.id, ProjectMembership.project_id, ProjectMembership.user_id, ProjectMembership.created_at]
        column_sortable_list = [ProjectMembership.created_at]
        form_excluded_columns = [ProjectMembership.created_at]

    class DocumentAdmin(ModelView, model=Document):
        name = "Document"
        name_plural = "Documents"
        icon = "fa-solid fa-file"
        column_list = [Document.id, Document.filename, Document.content_type, Document.status, Document.project_id, Document.created_at]
        column_searchable_list = [Document.filename]
        column_sortable_list = [Document.status, Document.created_at]
        form_excluded_columns = [Document.chunks, Document.created_at]

        async def delete_model(self, request: Request, pk: Any) -> None:
            from app.features.documents.service import delete_document

            async with async_session_factory() as db:
                try:
                    await delete_document(db, uuid.UUID(str(pk)))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to delete document %s via service: %s", pk, exc)
                    await super().delete_model(request, pk)

        @action(
            name="purge_ocr_cache",
            label="حذف کش OCR اسناد انتخابی",
            confirmation_message="آیا از حذف کش OCR اسناد انتخابی مطمئن هستید؟ با این کار در پردازش بعدی تصویر صفحات دوباره با هوش مصنوعی خوانده می‌شود.",
            add_in_detail=True,
            add_in_list=True,
        )
        async def purge_ocr_cache_action(self, request: Request) -> Response:
            pks = request.query_params.get("pks", "").split(",")
            from app.features.documents.ingestion.ocr_cache import purge_document_ocr_cache

            async with async_session_factory() as db:
                for pk in pks:
                    if pk:
                        try:
                            doc_uuid = uuid.UUID(pk)
                            await purge_document_ocr_cache(db, doc_uuid)
                        except Exception as exc:  # noqa: BLE001
                            logger.warning("Failed to purge OCR cache for %s: %s", pk, exc)
            referer = request.headers.get("Referer") or "/db-admin/document/list"
            return RedirectResponse(referer, status_code=302)

    class DocumentChunkAdmin(ModelView, model=DocumentChunk):
        name = "Document Chunk"
        name_plural = "Document Chunks"
        icon = "fa-solid fa-file-lines"
        column_list = [DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.chunk_index]
        column_details_exclude_list = [DocumentChunk.embedding, DocumentChunk.search_tsv]
        can_create = False
        form_excluded_columns = [DocumentChunk.embedding, DocumentChunk.search_tsv]

    class ProjectMemoryAdmin(ModelView, model=ProjectMemory):
        name = "Project Memory"
        name_plural = "Project Memories"
        icon = "fa-solid fa-brain"
        column_list = [ProjectMemory.id, ProjectMemory.project_id, ProjectMemory.created_by_user_id, ProjectMemory.category, ProjectMemory.created_at]
        column_details_exclude_list = [ProjectMemory.embedding]
        form_excluded_columns = [ProjectMemory.embedding, ProjectMemory.created_at, ProjectMemory.updated_at]

    class ConversationAdmin(ModelView, model=Conversation):
        name = "Conversation"
        name_plural = "Conversations"
        icon = "fa-solid fa-comments"
        column_list = [Conversation.id, Conversation.type, Conversation.title, Conversation.project_id, Conversation.created_by, Conversation.created_at]
        column_searchable_list = [Conversation.title]
        column_sortable_list = [Conversation.type, Conversation.created_at]
        form_excluded_columns = [Conversation.messages, Conversation.created_at]

    class MessageAdmin(ModelView, model=Message):
        name = "Message"
        name_plural = "Messages"
        icon = "fa-solid fa-message"
        column_list = [Message.id, Message.conversation_id, Message.sender_type, Message.sender_id, Message.created_at]
        column_sortable_list = [Message.created_at]
        can_create = False
        form_excluded_columns = [Message.conversation, Message.created_at]

    class DbQueryLogAdmin(ModelView, model=DbQueryLog):
        name = "Query Log"
        name_plural = "Query Logs"
        icon = "fa-solid fa-database"
        column_list = [DbQueryLog.id, DbQueryLog.user_id, DbQueryLog.status, DbQueryLog.duration_ms, DbQueryLog.row_count, DbQueryLog.created_at]
        column_searchable_list = [DbQueryLog.question]
        column_sortable_list = [DbQueryLog.status, DbQueryLog.created_at, DbQueryLog.duration_ms]
        can_create = False

    class SchemaHintAdmin(ModelView, model=SchemaHint):
        name = "Schema Hint"
        name_plural = "Schema Hints"
        icon = "fa-solid fa-lightbulb"
        column_list = [SchemaHint.id, SchemaHint.hint_key, SchemaHint.kind, SchemaHint.title]
        column_searchable_list = [SchemaHint.hint_key, SchemaHint.title]
        column_details_exclude_list = [SchemaHint.embedding]
        form_excluded_columns = [SchemaHint.embedding, SchemaHint.updated_at]

    class OcrCacheAdmin(ModelView, model=OcrCache):
        name = "OCR Cache"
        name_plural = "OCR Caches"
        icon = "fa-solid fa-memory"
        column_list = [
            OcrCache.source_filename,
            OcrCache.page_number,
            OcrCache.vision_model,
            OcrCache.text,
            OcrCache.rotation,
            OcrCache.created_at,
            OcrCache.cache_key,
        ]
        column_searchable_list = [OcrCache.source_filename, OcrCache.cache_key, OcrCache.text]
        column_sortable_list = [OcrCache.created_at, OcrCache.source_filename, OcrCache.page_number, OcrCache.vision_model]
        column_details_list = [
            OcrCache.source_filename,
            OcrCache.page_number,
            OcrCache.document_id,
            OcrCache.cache_key,
            OcrCache.text,
            OcrCache.vision_model,
            OcrCache.rotation,
            OcrCache.created_at,
        ]
        can_create = False
        can_edit = False
        can_delete = True

    class OCRInspectorAdmin(BaseView):
        name = "OCR Inspector"
        icon = "fa-solid fa-eye"

        def is_accessible(self, request: Request) -> bool:
            user_role = request.session.get("user_role")
            return user_role in (UserRole.SUPER_ADMIN.value, UserRole.ADMIN.value)

        def is_visible(self, request: Request) -> bool:
            return self.is_accessible(request)

        @expose("/ocr-inspector", methods=["GET"])
        async def inspector_page(self, request: Request) -> HTMLResponse | RedirectResponse:
            if not self.is_accessible(request):
                return RedirectResponse("/db-admin/login", status_code=302)
            return HTMLResponse(OCR_INSPECTOR_HTML)

    class BackupAdmin(BaseView):
        name = "پشتیبان‌گیری (Backup)"
        icon = "fa-solid fa-database"

        def is_accessible(self, request: Request) -> bool:
            user_role = request.session.get("user_role")
            return user_role == UserRole.SUPER_ADMIN.value

        def is_visible(self, request: Request) -> bool:
            return self.is_accessible(request)

        @expose("/backup", methods=["GET"])
        async def backup_page(self, request: Request) -> HTMLResponse | RedirectResponse:
            if not self.is_accessible(request):
                return RedirectResponse("/db-admin/login", status_code=302)
            html = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <title>مدیریت پشتیبان‌گیری پایگاه داده</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.rtl.min.css">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background-color: #f8fafc; padding: 2rem; }
    .card { border-radius: 1rem; border: 1px solid #e2e8f0; box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1); margin-bottom: 2rem; }
  </style>
</head>
<body>
  <div class="container" style="max-width: 800px;">
    <div class="d-flex align-items-center justify-content-between mb-4">
      <h2 class="h4 mb-0"><i class="fa-solid fa-database text-primary me-2"></i> پشتیبان‌گیری و بازگردانی پایگاه داده</h2>
      <a href="/db-admin" class="btn btn-outline-secondary btn-sm">بازگشت به پنل</a>
    </div>

    <div class="card p-4">
      <h5 class="card-title mb-3">۱. دانلود فایل بکاپ کامل (Export)</h5>
      <p class="text-muted small">تهیه و دانلود خروجی کامل پایگاه داده با فرمت استاندارد PostgreSQL (.dump).</p>
      <div>
        <a href="/db-admin/backup/export" class="btn btn-primary">
          <i class="fa-solid fa-download me-2"></i> دانلود فایل بکاپ (.dump)
        </a>
      </div>
    </div>

    <div class="card p-4">
      <h5 class="card-title mb-3">۲. بازگردانی فایل بکاپ (Import)</h5>
      <p class="text-muted small">انتخاب و بارگذاری فایل بکاپ (.dump یا .sql) برای بازگردانی پایگاه داده. توجه: اطلاعات فعلی با فایل جایگزین می‌شود.</p>
      <form action="/db-admin/backup/import" method="post" enctype="multipart/form-data" onsubmit="return confirm('آیا از بازگردانی پایگاه داده اطمینان دارید؟ تمام داده‌های فعلی جایگزین خواهند شد.');">
        <div class="mb-3">
          <input class="form-control" type="file" name="backup_file" accept=".dump,.sql,.sql.gz" required>
        </div>
        <button type="submit" class="btn btn-danger">
          <i class="fa-solid fa-upload me-2"></i> شروع بازگردانی و بارگذاری
        </button>
      </form>
    </div>
  </div>
</body>
</html>"""
            return HTMLResponse(html)

        @expose("/backup/export", methods=["GET"])
        async def export_action(self, request: Request) -> Response:
            if not self.is_accessible(request):
                return RedirectResponse("/db-admin/login", status_code=302)
            import os
            from starlette.background import BackgroundTask
            from starlette.responses import FileResponse
            from app.features.admin import backup_service
            tmp_path, filename = await backup_service.export_database_backup()
            return FileResponse(
                path=tmp_path,
                filename=filename,
                media_type="application/octet-stream",
                background=BackgroundTask(os.unlink, tmp_path),
            )

        @expose("/backup/import", methods=["POST"])
        async def import_action(self, request: Request) -> HTMLResponse | RedirectResponse:
            if not self.is_accessible(request):
                return RedirectResponse("/db-admin/login", status_code=302)
            import os, tempfile, shutil
            from app.features.admin import backup_service
            form = await request.form()
            file_upload = form.get("backup_file")
            if not file_upload or not hasattr(file_upload, "file"):
                return HTMLResponse("<script>alert('فایلی ارسال نشد.'); window.location.href='/db-admin/backup';</script>")
            filename = getattr(file_upload, "filename", "upload.dump")
            suffix = ".dump" if filename.endswith(".dump") else ".sql"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_f:
                tmp_path = tmp_f.name
                shutil.copyfileobj(file_upload.file, tmp_f)
            try:
                res = await backup_service.import_database_backup(tmp_path)
                msg = res.get("message", "پایگاه داده با موفقیت بازگردانی شد.")
                return HTMLResponse(f"<script>alert('{msg}'); window.location.href='/db-admin/backup';</script>")
            except Exception as e:
                return HTMLResponse(f"<script>alert('خطا در بازگردانی: {e}'); window.location.href='/db-admin/backup';</script>")
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)

    admin.add_view(UserAdmin)
    admin.add_view(RefreshTokenAdmin)
    admin.add_view(TeamAdmin)
    admin.add_view(TeamMembershipAdmin)
    admin.add_view(ProjectAdmin)
    admin.add_view(ProjectMembershipAdmin)
    admin.add_view(DocumentAdmin)
    admin.add_view(DocumentChunkAdmin)
    admin.add_view(OcrCacheAdmin)
    admin.add_view(ProjectMemoryAdmin)
    admin.add_view(ConversationAdmin)
    admin.add_view(MessageAdmin)
    admin.add_view(DbQueryLogAdmin)
    admin.add_view(SchemaHintAdmin)
    admin.add_base_view(OCRInspectorAdmin)
    admin.add_base_view(BackupAdmin)

    logger.info("SQLAdmin panel mounted at /db-admin")
