import uuid

import jwt as pyjwt
from fastapi import APIRouter, Depends, File, Query, UploadFile, WebSocket, WebSocketDisconnect, status as ws_status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_factory, get_db
from app.core.dependencies import UserContext, get_current_user_context
from app.core.exceptions import BadRequestError, ForbiddenError
from app.core.security import decode_access_token
from app.features.access_control.service import get_user_led_team_ids, get_user_team_ids
from app.features.auth.models import User
from app.features.chat import service, turns
from app.features.chat.dependencies import require_conversation_access
from app.features.chat.financial import messages_for_reader
from app.features.chat.models import Conversation, ConversationType
from app.features.chat.schemas import (
    ChatRequest,
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
    ConversationUpdate,
    GroupMessageCreate,
    MessageRead,
)
from app.features.chat.ws import manager as ws_manager
from app.features.documents import service as documents_service
from app.features.documents.schemas import (
    BatchUploadItem,
    BatchUploadResponse,
    DocumentPreviewResponse,
    DocumentRead,
    DocumentUploadResponse,
)
from app.features.projects.models import Project
from app.features.projects.service import get_user_project_permissions
from app.features.usage.service import enforce_quota

router = APIRouter(prefix="/chat", tags=["chat"])
settings = get_settings()
_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@router.post("")
async def chat(
    payload: ChatRequest,
    context: UserContext = Depends(get_current_user_context),
):
    """Personal AI chat: creates/continues a private conversation and starts the assistant's turn.

    The turn runs detached from this request and is saved even if the client disconnects; the SSE response just follows
    it. 409 if the assistant is still answering in this conversation (re-attach with `GET …/stream` instead)."""
    await enforce_quota(context.user)  # 429 before anything is saved or streamed
    turn = await service.begin_personal_turn(context, payload.conversation_id, payload.message)
    return StreamingResponse(turns.follow(turn), media_type="text/event-stream", headers=_SSE_HEADERS)


@router.get("/conversations/{conversation_id}/stream")
async def attach_to_turn(
    message_id: uuid.UUID | None = Query(None, description="The generating assistant reply the client is following"),
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
):
    """Re-attach to an assistant reply that is still being generated: a `snapshot` of what exists so far, then the live
    events up to `done`. `idle` means nothing is running. Only the conversation's owner may follow its turns."""
    if conversation.type != ConversationType.PERSONAL or conversation.created_by != context.id:
        raise ForbiddenError("Only the owner can follow a personal conversation's live reply")
    return StreamingResponse(
        service.attach_personal_turn(conversation.id, message_id), media_type="text/event-stream", headers=_SSE_HEADERS
    )


@router.post("/conversations/{conversation_id}/stop")
async def stop_turn(
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
):
    """Stops the assistant's running turn; the partial answer is kept (`status=stopped`)."""
    if conversation.type != ConversationType.PERSONAL or conversation.created_by != context.id:
        raise ForbiddenError("Only the owner can stop a personal conversation's reply")
    return {"stopped": await service.stop_personal_turn(conversation.id)}


@router.post("/conversations", response_model=ConversationRead)
async def create_conversation(
    payload: ConversationCreate,
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.create_conversation(db, context, payload)


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(
    context: UserContext = Depends(get_current_user_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_user_conversations(db, context)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    await turns.fail_stale_turns(db, conversation.id)  # a reply orphaned by a restart must not look "generating" forever
    await db.refresh(conversation, attribute_names=["messages"])
    detail = ConversationDetail.model_validate(conversation)
    detail.messages = messages_for_reader(conversation.messages, context.can_use_accounting)
    return detail


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(
    after: uuid.UUID | None = None,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Catch-up fetch for a client reconnecting to the websocket: messages
    strictly newer than `after` (or the full history if omitted)."""
    messages = await service.list_messages_after(db, conversation.id, after)
    return messages_for_reader(messages, context.can_use_accounting)


@router.patch("/conversations/{conversation_id}", response_model=ConversationRead)
async def update_conversation(
    payload: ConversationUpdate,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    return await service.update_conversation(
        db, context, conversation, title=payload.title, linked_project_id=payload.linked_project_id
    )


@router.post("/conversations/{conversation_id}/messages", response_model=MessageRead)
async def post_group_message(
    payload: GroupMessageCreate,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    if conversation.type != ConversationType.PROJECT_GROUP:
        raise BadRequestError("Only project group chats accept plain posted messages")
    return await service.post_group_message(db, context, conversation, payload.content)


@router.post("/conversations/{conversation_id}/documents", response_model=DocumentUploadResponse)
async def upload_conversation_document(
    file: UploadFile = File(...),
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    await enforce_quota(context.user)
    file_bytes = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise BadRequestError("File exceeds the maximum allowed upload size")

    document = await documents_service.upload_conversation_document(
        db,
        conversation_id=conversation.id,
        filename=file.filename or "untitled",
        content_type=file.content_type or "application/octet-stream",
        file_bytes=file_bytes,
        uploaded_by=context.id,
    )
    return DocumentUploadResponse(document=document)


@router.post("/conversations/{conversation_id}/documents/batch", response_model=BatchUploadResponse)
async def upload_conversation_documents_batch(
    files: list[UploadFile] = File(...),
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    await enforce_quota(context.user)
    results = await documents_service.upload_documents_batch(
        db, files, uploaded_by=context.id, project_id=None, conversation_id=conversation.id
    )
    return BatchUploadResponse.from_items(
        [
            BatchUploadItem(
                filename=filename,
                status="accepted" if document is not None else "rejected",
                document=document,
                error=error,
            )
            for filename, document, error in results
        ]
    )


@router.get("/conversations/{conversation_id}/documents", response_model=list[DocumentRead])
async def list_conversation_documents(
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Catch-up/poll endpoint for files uploaded into this conversation - each
    row's `status` reflects whether ingestion has finished (`ready`/`failed`)
    or is still running (`processing`). A `document_status` event is also
    pushed on this conversation's websocket the moment ingestion completes,
    so a connected client doesn't have to poll."""
    return await documents_service.list_conversation_documents(db, conversation.id)


@router.get("/conversations/{conversation_id}/documents/{document_id}/file")
async def get_conversation_document_file(
    document_id: uuid.UUID,
    disposition: str = Query("inline", pattern="^(inline|attachment)$"),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    document = await documents_service.get_document(db, document_id)
    if document.conversation_id != conversation.id:
        raise BadRequestError("This document does not belong to the given conversation")
    return documents_service.get_document_file_response(document, disposition=disposition)


@router.get("/conversations/{conversation_id}/documents/{document_id}/download")
async def download_conversation_document(
    document_id: uuid.UUID,
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    document = await documents_service.get_document(db, document_id)
    if document.conversation_id != conversation.id:
        raise BadRequestError("This document does not belong to the given conversation")
    return documents_service.get_document_file_response(document, disposition="attachment")


@router.get("/conversations/{conversation_id}/documents/{document_id}/preview", response_model=DocumentPreviewResponse)
async def get_conversation_document_preview(
    document_id: uuid.UUID,
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    document = await documents_service.get_document(db, document_id)
    if document.conversation_id != conversation.id:
        raise BadRequestError("This document does not belong to the given conversation")
    return await documents_service.get_document_preview(db, document)


async def _authenticate_websocket(db: AsyncSession, token: str) -> UserContext | None:
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
    except pyjwt.PyJWTError:
        return None
    if user_id is None:
        return None

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        return None

    team_ids = await get_user_team_ids(db, user.id)
    led_team_ids = await get_user_led_team_ids(db, user.id)
    project_permissions = await get_user_project_permissions(db, user.id)
    return UserContext(user=user, team_ids=team_ids, led_team_ids=led_team_ids,
                       project_ids=list(project_permissions), project_permissions=project_permissions)


@router.websocket("/conversations/{conversation_id}/ws")
async def conversation_websocket(
    websocket: WebSocket,
    conversation_id: uuid.UUID,
    token: str = Query(...),
):
    # Browsers can't set an Authorization header on a WebSocket handshake, so
    # the access token travels as a query param instead.
    async with async_session_factory() as db:
        context = await _authenticate_websocket(db, token)
        if context is None:
            await websocket.close(code=ws_status.WS_1008_POLICY_VIOLATION)
            return

        conversation = await db.get(Conversation, conversation_id)
        if conversation is None:
            await websocket.close(code=ws_status.WS_1008_POLICY_VIOLATION)
            return

        if conversation.type == ConversationType.PERSONAL:
            allowed = conversation.created_by == context.id or context.is_admin
        else:
            allowed = context.is_project_member(conversation.project_id)
            if not allowed:
                project = await db.get(Project, conversation.project_id)
                allowed = project is not None and context.leads_team(project.team_id)

        if not allowed:
            await websocket.close(code=ws_status.WS_1008_POLICY_VIOLATION)
            return

    await ws_manager.connect(conversation_id, websocket)
    try:
        while True:
            # Sending happens over REST (so every message is persisted before
            # it's broadcast); this loop just keeps the connection open and
            # detects the client going away.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(conversation_id, websocket)
