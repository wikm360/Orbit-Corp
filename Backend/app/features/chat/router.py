import json
import uuid
from pathlib import Path

import jwt as pyjwt
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, WebSocket, WebSocketDisconnect, status as ws_status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import policy
from app.core.config import get_settings
from app.core.database import async_session_factory, get_db
from app.core.dependencies import UserContext, build_user_context, get_current_user_context
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import decode_access_token
from app.features.auth.models import User
from app.features.chat import service, turns
from app.features.chat.dependencies import require_conversation_access
from app.features.chat import generated_files
from app.features.chat.financial import messages_for_reader
from app.features.chat.models import Conversation, ConversationType, GeneratedFile, Message
from app.features.chat.schemas import (
    ChatRequest,
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
    ConversationUpdate,
    GroupMessageCreate,
    MAX_MESSAGE_ATTACHMENTS,
    MessageRead,
    VoiceMessageResponse,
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
from app.features.usage.service import enforce_quota

router = APIRouter(prefix="/chat", tags=["chat"])
settings = get_settings()
_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
# Cap on the waveform the client sends with a voice clip (rendering data only, not audio).
_MAX_PEAK_VALUES = 128


@router.get("/runtime-settings")
async def chat_runtime_settings(context: UserContext = Depends(get_current_user_context)):
    """Returns chat controls that are safe for the current client to display."""
    return {"forced_reasoning_effort": settings.llm_reasoning_effort or None}


@router.post("")
async def chat(
    payload: ChatRequest,
    context: UserContext = Depends(get_current_user_context),
):
    """Personal AI chat: creates/continues a private conversation and starts the assistant's turn.

    The turn runs detached from this request and is saved even if the client disconnects; the SSE response just follows
    it. 409 if the assistant is still answering in this conversation (re-attach with `GET …/stream` instead)."""
    await enforce_quota(context.user)  # 429 before anything is saved or streamed
    turn = await service.begin_personal_turn(
        context, payload.conversation_id, payload.message, payload.reasoning_effort, payload.attachment_ids
    )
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
    return await service.post_group_message(
        db, context, conversation, payload.content,
        reasoning_effort=payload.reasoning_effort, attachment_ids=payload.attachment_ids,
    )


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


@router.delete("/conversations/{conversation_id}/documents/{document_id}", status_code=204)
async def delete_conversation_document(
    document_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Takes a file back out of the composer: only its uploader, and only before it was sent with a message."""
    document = await documents_service.get_document(db, document_id)
    if document.conversation_id != conversation.id:
        raise BadRequestError("This document does not belong to the given conversation")
    if document.uploaded_by != context.id:
        raise ForbiddenError("Only the uploader can remove this file")
    if document.message_id is not None:
        raise ConflictError("This file was already sent with a message")
    await documents_service.delete_document(db, document.id)


@router.get("/conversations/{conversation_id}/generated-files/{file_id}")
async def download_generated_file(
    file_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """An Excel file the assistant made in this chat."""
    record = await db.get(GeneratedFile, file_id)
    if record is None or record.conversation_id != conversation.id:
        raise NotFoundError("File not found")
    if not context.can_use_accounting and await generated_files.needs_accounting(db, record):
        raise ForbiddenError("This file holds accounting data")
    path = generated_files.file_path(record.id)
    if not path.is_file():
        raise NotFoundError("File not found")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=record.filename,
    )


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


@router.post("/conversations/{conversation_id}/voice", response_model=VoiceMessageResponse)
async def send_voice_message(
    file: UploadFile = File(...),
    duration_seconds: float = Form(...),
    peaks: str = Form("[]"),
    reasoning_effort: str | None = Form(None),
    attachment_ids: str = Form("[]"),
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Posts a voice message: the clip is transcribed by the STT service and saved as a regular
    message whose `content` is the transcript. Personal chats immediately start the assistant's
    turn (attach to it with `GET …/stream?message_id=`); group chats follow the text rule and only
    answer when the transcript starts with the trigger token. `turn_started=false` on a personal
    chat means the clip was saved but no turn is running (STT failed, or another turn was active)."""
    await enforce_quota(context.user)  # 429 before anything is saved, like the text endpoint
    wav_bytes = await file.read()
    max_bytes = settings.voice_max_size_mb * 1024 * 1024
    if len(wav_bytes) > max_bytes:
        raise BadRequestError("Voice recording exceeds the maximum allowed size")
    if not 0 < duration_seconds <= settings.voice_max_duration_seconds:
        raise BadRequestError("Voice recording duration is out of the allowed range")
    try:
        peak_values = [float(value) for value in json.loads(peaks)]
    except ValueError:
        raise BadRequestError("peaks must be a JSON array of numbers")
    if len(peak_values) > _MAX_PEAK_VALUES or any(value < 0 or value > 1 for value in peak_values):
        raise BadRequestError("peaks must contain at most 128 normalised values in [0, 1]")

    try:
        attached = [uuid.UUID(value) for value in json.loads(attachment_ids)]
    except (ValueError, TypeError, AttributeError):
        raise BadRequestError("attachment_ids must be a JSON array of document ids")
    if len(attached) > MAX_MESSAGE_ATTACHMENTS:
        raise BadRequestError("Too many attachments")

    allowed_efforts = {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
    if reasoning_effort and reasoning_effort not in allowed_efforts:
        raise BadRequestError("Unsupported reasoning_effort")
    effort = reasoning_effort or None
    outcome = await service.send_voice_message(
        db, context, conversation, wav_bytes, duration_seconds, peak_values, effort, attached
    )
    return VoiceMessageResponse(
        message=messages_for_reader([outcome.message], context.can_use_accounting)[0],
        turn_started=outcome.turn_started,
        assistant_message_id=outcome.assistant_message_id,
    )


@router.get("/conversations/{conversation_id}/messages/{message_id}/audio")
async def get_voice_message_audio(
    message_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Streams the recording of a voice message (16 kHz mono WAV) for playback."""
    message = await db.get(Message, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise NotFoundError("Message not found")
    if not message.audio_path:
        raise BadRequestError("This message has no recording")
    clip = Path(settings.upload_dir) / message.audio_path
    if not clip.is_file():
        raise NotFoundError("Recording not found")
    return FileResponse(clip, media_type="audio/wav", filename=f"voice-{message_id}.wav")


@router.post("/conversations/{conversation_id}/messages/{message_id}/transcribe", response_model=VoiceMessageResponse)
async def retry_voice_transcription(
    message_id: uuid.UUID,
    context: UserContext = Depends(get_current_user_context),
    conversation: Conversation = Depends(require_conversation_access),
    db: AsyncSession = Depends(get_db),
):
    """Re-runs speech-to-text over a voice message whose first attempt failed. Only the sender may retry."""
    await enforce_quota(context.user)
    message = await db.get(Message, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise NotFoundError("Message not found")
    outcome = await service.retry_transcription(db, context, conversation, message)
    return VoiceMessageResponse(
        message=messages_for_reader([outcome.message], context.can_use_accounting)[0],
        turn_started=outcome.turn_started,
        assistant_message_id=outcome.assistant_message_id,
    )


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

    return await build_user_context(db, user)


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
            project = await db.get(Project, conversation.project_id)
            allowed = project is not None and policy.can_participate_in_project(context, project)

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
