import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import func, or_, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import policy
from app.core.config import get_settings
from app.core.database import async_session_factory
from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.features.agent.engine import AgentEngine, AgentTurnResult, finalize_sql_roles
from app.features.chat.financial import has_financial_artifacts, messages_for_reader
from app.features.chat import turns
from app.features.chat.models import Conversation, ConversationType, Message, MessageStatus, SenderType
from app.features.chat.schemas import ConversationCreate, MessageRead
from app.features.chat.ws import manager as ws_manager
from app.features.documents.models import Document
from app.features.projects.service import get_project
from app.features.usage.service import is_blocked
from app.providers.stt_provider import get_stt_provider

settings = get_settings()

DEFAULT_PERSONAL_TITLE = "New conversation"
DEFAULT_GROUP_TITLE = "New group conversation"
_PLACEHOLDER_TITLES = {DEFAULT_PERSONAL_TITLE, DEFAULT_GROUP_TITLE}
_MAX_TITLE_LENGTH = 80


def _title_from_message(text: str) -> str:
    """A short title from a chat's first message: the AI trigger token is
    dropped (it's routing, not content) and whitespace collapsed."""
    cleaned = text.strip()
    if cleaned.lower().startswith(settings.ai_trigger_token.lower()):
        cleaned = cleaned[len(settings.ai_trigger_token) :]
    cleaned = " ".join(cleaned.split())
    return cleaned[:_MAX_TITLE_LENGTH]


def _title_source(text: str, attachments: list[Document]) -> str:
    """What names a chat: the message text, or the first file's name for a message that is only files."""
    return text if text.strip() or not attachments else attachments[0].filename


async def _auto_title_on_first_message(
    db: AsyncSession, conversation: Conversation, first_message: str
) -> bool:
    """Names a conversation after its first message, but only if nobody named
    it: a chat created up front (a group chat, or a personal chat linked to a
    project) starts with a placeholder title and no messages. A title the user
    chose is never overwritten. Returns whether the title changed; the caller
    commits."""
    if conversation.title not in _PLACEHOLDER_TITLES:
        return False
    has_messages = await db.scalar(
        select(Message.id).where(Message.conversation_id == conversation.id).limit(1)
    )
    title = _title_from_message(first_message)
    if has_messages is not None or not title:
        return False
    conversation.title = title
    return True

_agent_engine = AgentEngine()


async def _pending_attachments(
    db: AsyncSession, context: UserContext, conversation_id: uuid.UUID, attachment_ids: list[uuid.UUID]
) -> list[Document]:
    """The caller's own not-yet-sent uploads of this chat, in upload order. 400 if any id is something else."""
    wanted = set(attachment_ids)
    if not wanted:
        return []
    result = await db.execute(
        select(Document)
        .where(
            Document.id.in_(wanted),
            Document.conversation_id == conversation_id,
            Document.uploaded_by == context.id,
            Document.message_id.is_(None),
        )
        .order_by(Document.created_at, Document.filename)
        .with_for_update()
    )
    documents = list(result.scalars().all())
    if len(documents) != len(wanted):
        raise BadRequestError("Some attachments are not available to send with this message")
    return documents


async def _save_user_message(db: AsyncSession, message: Message, attachments: list[Document]) -> None:
    """Commits a user message together with the files sent with it."""
    db.add(message)
    if attachments:
        await db.flush()
        for document in attachments:
            document.message_id = message.id
    await db.commit()
    await db.refresh(message)


# ---------------------------------------------------------------------------
# Conversation management
# ---------------------------------------------------------------------------


async def create_conversation(
    db: AsyncSession, context: UserContext, payload: ConversationCreate
) -> Conversation:
    if payload.type == ConversationType.PROJECT_GROUP:
        project = await get_project(db, payload.project_id)
        if not policy.can_participate_in_project(context, project):
            raise ForbiddenError("You are not a member of this project")
        # Deliberately not `project.name` - a group chat's title is its own
        # independent, editable field, not a stand-in for the project name.
        title = payload.title or DEFAULT_GROUP_TITLE
        linked_project_id = None
    else:
        if payload.linked_project_id is not None and not context.can_read_project(payload.linked_project_id):
            raise ForbiddenError("You do not have access to the project you're trying to link")
        title = payload.title or DEFAULT_PERSONAL_TITLE
        linked_project_id = payload.linked_project_id

    conversation = Conversation(
        type=payload.type,
        project_id=payload.project_id,
        linked_project_id=linked_project_id,
        created_by=context.id,
        title=title,
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


async def update_conversation(
    db: AsyncSession,
    context: UserContext,
    conversation: Conversation,
    *,
    title: str | None,
    linked_project_id: uuid.UUID | None,
) -> Conversation:
    """`title` applies to any conversation type (omit to leave it
    untouched). `linked_project_id` only applies to personal conversations -
    a group conversation must still send it as `null` (the field is
    required in the request schema), which is a harmless no-op here."""
    if conversation.type == ConversationType.PERSONAL:
        if linked_project_id is not None and not context.can_read_project(linked_project_id):
            raise ForbiddenError("You do not have access to the project you're trying to link")
        conversation.linked_project_id = linked_project_id
    elif linked_project_id is not None:
        raise BadRequestError("Only personal conversations can have a linked project")

    if title is not None:
        conversation.title = title

    await db.commit()
    await db.refresh(conversation)
    return conversation


async def list_user_conversations(db: AsyncSession, context: UserContext) -> list[Conversation]:
    conditions = [Conversation.created_by == context.id]
    if context.project_ids:
        conditions.append(Conversation.project_id.in_(context.project_ids))
    result = await db.execute(
        select(Conversation).where(or_(*conditions)).order_by(Conversation.created_at.desc())
    )
    conversations = list(result.scalars().all())
    active = await turns.conversations_with_active_turn(db, [conversation.id for conversation in conversations])
    for conversation in conversations:
        conversation.has_active_turn = conversation.id in active  # transient flag read by ConversationRead
    return conversations


async def list_messages_after(
    db: AsyncSession, conversation_id: uuid.UUID, after: uuid.UUID | None
) -> list[Message]:
    """Catch-up fetch used after a websocket reconnect: everything strictly
    newer than `after`, or the full history if `after` is None."""
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if after is not None:
        anchor = await db.get(Message, after)
        if anchor is not None:
            # (created_at, id) is a total order: messages sharing a timestamp
            # are neither skipped nor repeated across catch-up fetches.
            stmt = stmt.where(
                tuple_(Message.created_at, Message.id) > tuple_(anchor.created_at, anchor.id)
            )
    result = await db.execute(stmt.order_by(Message.created_at, Message.id))
    return list(result.scalars().all())


def _serialize_message(message: Message) -> dict:
    # Broadcast to every member of the chat at once, so accounting content is always withheld here; clients fetch it
    # over REST where it is filtered per reader.
    return messages_for_reader([message], can_use_accounting=False)[0].model_dump(mode="json")


# ---------------------------------------------------------------------------
# Personal chat (1:1 with the AI, request/response streamed over SSE)
# ---------------------------------------------------------------------------


logger = logging.getLogger(__name__)

_LLM_FAILURE_WITH_RESULT = (
    "\n\n⚠️ ارتباط با مدل زبانی در میانهٔ نوشتن پاسخ قطع شد؛ نتیجهٔ دریافت‌شده از پایگاه داده در جدول مرجع زیر آمده است."
)
_LLM_FAILURE = "⚠️ ارتباط با مدل زبانی قطع شد و پاسخ کامل نشد. لطفاً دوباره تلاش کنید."


def _failed_turn_result(partial_text: str, artifacts: list[dict]) -> AgentTurnResult:
    """What the user gets when the model stream dies mid-turn: whatever was streamed + an explanation + any tool evidence already produced."""
    note = _LLM_FAILURE_WITH_RESULT if artifacts else ("\n\n" + _LLM_FAILURE if partial_text else _LLM_FAILURE)
    return AgentTurnResult(content=partial_text + note, citations=[], artifacts=artifacts)


async def get_or_create_personal_conversation(
    db: AsyncSession, context: UserContext, conversation_id: uuid.UUID | None, first_message: str
) -> Conversation:
    if conversation_id is not None:
        conversation = await db.get(Conversation, conversation_id)
        if (
            conversation is not None
            and conversation.type == ConversationType.PERSONAL
            and conversation.created_by == context.id
        ):
            return conversation

    conversation = Conversation(
        type=ConversationType.PERSONAL,
        created_by=context.id,
        title=_title_from_message(first_message) or DEFAULT_PERSONAL_TITLE,
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


_STOPPED_NOTE = "⏹ پاسخ به درخواست شما متوقف شد."


def _stopped_turn_result(partial_text: str, artifacts: list[dict]) -> AgentTurnResult:
    """What the user keeps when they press Stop: the partial answer plus a note, and any tool evidence already produced."""
    note = _STOPPED_NOTE if not partial_text else "\n\n" + _STOPPED_NOTE
    return AgentTurnResult(content=partial_text + note, citations=[], artifacts=artifacts)


def effective_reasoning_effort(requested: str | None) -> str | None:
    """The effort a chat turn really runs with: `LLM_REASONING_EFFORT` from the server env always wins (the client can't
    change it and the UI hides the control); only when it is empty does the user's own choice apply. None = send nothing."""
    return settings.llm_reasoning_effort or requested or None


async def begin_personal_turn(
    context: UserContext,
    conversation_id: uuid.UUID | None,
    user_message: str,
    reasoning_effort: str | None = None,
    attachment_ids: list[uuid.UUID] | None = None,
) -> turns.ActiveTurn:
    """Saves the user message and an empty `generating` assistant reply, then runs the turn as a detached task.

    The HTTP response only follows the turn (`turns.follow`): closing the page, reloading or navigating away no longer
    loses the answer, and the conversation can be re-attached (`attach_personal_turn`) while it is still running.
    Owns its DB session: FastAPI (< 0.118) closes request-scoped `yield` dependencies before a StreamingResponse body
    starts, and the turn outlives the request anyway.
    """
    async with async_session_factory() as db:
        if attachment_ids and conversation_id is None:
            raise BadRequestError("Attachments belong to an existing conversation")
        conversation = await get_or_create_personal_conversation(db, context, conversation_id, user_message)
        await turns.fail_stale_turns(db, conversation.id)
        if turns.get_active_turn(conversation.id) is not None or await turns.has_fresh_generating_reply(db, conversation.id):
            raise ConflictError("The assistant is still answering in this conversation")

        attachments = await _pending_attachments(db, context, conversation.id, attachment_ids or [])
        await _auto_title_on_first_message(db, conversation, _title_source(user_message, attachments))
        # Two commits on purpose: both rows would otherwise share one `now()` and the reply could sort before the question.
        await _save_user_message(
            db,
            Message(conversation_id=conversation.id, sender_type=SenderType.USER, sender_id=context.id, content=user_message),
            attachments,
        )
        reply = Message(
            conversation_id=conversation.id,
            sender_type=SenderType.ASSISTANT,
            content="",
            status=MessageStatus.GENERATING.value,
            steps=[],
            updated_at=datetime.now(timezone.utc),
        )
        db.add(reply)
        await db.commit()
        await db.refresh(reply)
        conversation_uuid, reply_uuid, title = conversation.id, reply.id, conversation.title

    turn = turns.ActiveTurn(conversation_id=conversation_uuid, message_id=reply_uuid, user_id=context.id)
    turns.register(turn)
    turn.publish("start", {"conversation_id": str(conversation_uuid), "title": title, "message_id": str(reply_uuid)})
    turn.task = turns.spawn(_run_personal_turn(turn, context, effective_reasoning_effort(reasoning_effort)))
    return turn


async def _run_personal_turn(turn: turns.ActiveTurn, context: UserContext, reasoning_effort: str | None = None) -> None:
    """The turn itself: runs the agent, publishes its events, and always ends with the reply saved and a `done` event."""
    checkpoint = asyncio.create_task(turns.checkpoint_loop(turn))
    status = MessageStatus.COMPLETED
    cancelled_externally = False
    result: AgentTurnResult
    try:
        try:
            async with async_session_factory() as db:
                conversation = await db.get(Conversation, turn.conversation_id)

                async def on_agent_event(event: str, data: dict) -> None:
                    turn.record(event, data)
                    # Wire-compatible with the client's existing SSE event names.
                    turn.publish("status" if event == "agent_activity" else event, data)

                turn.engine_running = True
                result = await _agent_engine.run_agent_loop(db, conversation, context, on_agent_event, reasoning_effort)
        except asyncio.CancelledError:
            if turn.stop_requested:
                status = MessageStatus.STOPPED
                partial = turn.text()
                result = _stopped_turn_result(partial, turn.artifacts)
                turn.publish("delta", {"content": result.content[len(partial) :]})
            else:  # the server is shutting down
                cancelled_externally = True
                status = MessageStatus.FAILED
                partial = turn.text()
                result = AgentTurnResult(
                    content=(partial + "\n\n" if partial else "") + turns.INTERRUPTED_NOTE, citations=[], artifacts=turn.artifacts
                )
        except Exception:
            # Typically the LLM gateway dropped the stream. Keep what we have.
            logger.exception("Agent turn failed in conversation %s", turn.conversation_id)
            status = MessageStatus.FAILED
            partial = turn.text()
            result = _failed_turn_result(partial, turn.artifacts)
            turn.publish("delta", {"content": result.content[len(partial) :]})
        finally:
            turn.engine_running = False

        checkpoint.cancel()
        finalize_sql_roles(result.artifacts)  # a stopped/failed turn never reached the engine's own call
        turn.close_steps("failed" if status == MessageStatus.FAILED else "completed")
        try:
            async with async_session_factory() as db:
                await db.execute(
                    update(Message)
                    .where(Message.id == turn.message_id)
                    .values(
                        content=result.content,
                        sources=[s.model_dump() for s in result.citations],
                        artifacts=result.artifacts,
                        contains_financial=has_financial_artifacts(result.artifacts),
                        unverified_numbers=result.unverified_numbers or None,  # persisted so the guard warning survives reloads
                        steps=[dict(step) for step in turn.steps],
                        status=status.value,
                        updated_at=func.now(),
                    )
                )
                await db.commit()
        except Exception:
            logger.exception("Saving the reply of turn %s failed", turn.message_id)

        turn.publish(
            "done",
            {
                "sources": [s.model_dump() for s in result.citations],
                "artifacts": result.artifacts,
                "message_id": str(turn.message_id),
                # Soft number-guard signal (phase 3): numbers in the answer that no tool output contains.
                "unverified_numbers": result.unverified_numbers,
                "status": status.value,
            },
        )
    finally:
        checkpoint.cancel()
        turn.finish()
        turns.unregister(turn)
    if cancelled_externally:
        raise asyncio.CancelledError


async def _spawn_personal_reply(
    context: UserContext, conversation_id: uuid.UUID, title: str, trigger_message_id: uuid.UUID,
    reasoning_effort: str | None = None,
) -> turns.ActiveTurn:
    """Creates the empty `generating` reply for an already-persisted trigger message and spawns the turn.

    Used by the voice-message flow, where the trigger (the voice message carrying the transcript) was
    committed by the request's own session before this runs. 409 on a running turn, same as `begin_personal_turn`."""
    async with async_session_factory() as db:
        conversation = await db.get(Conversation, conversation_id)
        await turns.fail_stale_turns(db, conversation.id)
        if turns.get_active_turn(conversation.id) is not None or await turns.has_fresh_generating_reply(db, conversation.id):
            raise ConflictError("The assistant is still answering in this conversation")
        reply = Message(
            conversation_id=conversation.id,
            sender_type=SenderType.ASSISTANT,
            content="",
            status=MessageStatus.GENERATING.value,
            steps=[],
            updated_at=datetime.now(timezone.utc),
        )
        db.add(reply)
        await db.commit()
        await db.refresh(reply)
        conversation_uuid, reply_uuid = conversation.id, reply.id

    turn = turns.ActiveTurn(conversation_id=conversation_uuid, message_id=reply_uuid, user_id=context.id)
    turns.register(turn)
    turn.publish("start", {"conversation_id": str(conversation_uuid), "title": title, "message_id": str(reply_uuid)})
    turn.task = turns.spawn(_run_personal_turn(turn, context, effective_reasoning_effort(reasoning_effort)))
    return turn


async def stop_personal_turn(conversation_id: uuid.UUID) -> bool:
    """Stops a running turn owned by this process; the partial answer is kept. False if nothing could be stopped here."""
    turn = turns.get_active_turn(conversation_id)
    if turn is None or turn.finished or turn.task is None:
        return False
    turn.stop_requested = True
    if turn.engine_running:
        turn.task.cancel()
    return True


async def attach_personal_turn(conversation_id: uuid.UUID, message_id: uuid.UUID | None) -> AsyncIterator[str]:
    """Re-attaches a client to a running turn: a snapshot of the reply so far, then the live events until `done`."""
    turn = turns.get_active_turn(conversation_id)
    if turn is not None:
        async for frame in turns.follow(turn, snapshot=True):
            yield frame
        return
    async for frame in _follow_reply_row(conversation_id, message_id):
        yield frame


async def _follow_reply_row(conversation_id: uuid.UUID, message_id: uuid.UUID | None) -> AsyncIterator[str]:
    """Fallback when the turn is not running in this process: read the reply row (checkpointed by whoever runs it)."""
    last_marker: tuple[int, int] | None = None
    last_ping = asyncio.get_running_loop().time()
    while True:
        async with async_session_factory() as db:
            await turns.fail_stale_turns(db, conversation_id)
            if message_id is not None:
                reply = await db.get(Message, message_id)
                if reply is not None and reply.conversation_id != conversation_id:
                    reply = None
            else:
                reply = await db.scalar(
                    select(Message)
                    .where(Message.conversation_id == conversation_id, Message.sender_type == SenderType.ASSISTANT)
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(1)
                )
        if reply is None:
            yield turns.sse_frame("idle", {})
            return
        marker = (len(reply.content), len(reply.steps or []))
        if marker != last_marker or reply.status != MessageStatus.GENERATING.value:
            last_marker = marker
            yield turns.sse_frame(
                "snapshot",
                {
                    "message_id": str(reply.id),
                    "content": reply.content,
                    "artifacts": reply.artifacts,
                    "steps": reply.steps or [],
                    "status": reply.status,
                },
            )
        if reply.status != MessageStatus.GENERATING.value:
            yield turns.sse_frame(
                "done",
                {
                    "sources": reply.sources,
                    "artifacts": reply.artifacts,
                    "message_id": str(reply.id),
                    "unverified_numbers": reply.unverified_numbers or [],
                    "status": reply.status,
                },
            )
            return
        await asyncio.sleep(1.0)
        if asyncio.get_running_loop().time() - last_ping >= turns.SSE_HEARTBEAT_SECONDS:
            yield ": ping\n\n"
            last_ping = asyncio.get_running_loop().time()


# ---------------------------------------------------------------------------
# Project group chat (multi-user, delivered over the conversation's websocket)
# ---------------------------------------------------------------------------


async def post_group_message(
    db: AsyncSession, context: UserContext, conversation: Conversation, content: str, audio: "VoiceAudio | None" = None,
    reasoning_effort: str | None = None,
    attachment_ids: list[uuid.UUID] | None = None,
) -> Message:
    """Persists then broadcasts a human message. If it starts with the AI
    trigger token, schedules the assistant's reply as a background task that
    streams and broadcasts on its own (not part of this response).
    `audio` attaches the recording of a voice message (content is its transcript)."""
    attachments = await _pending_attachments(db, context, conversation.id, attachment_ids or [])
    retitled = await _auto_title_on_first_message(db, conversation, _title_source(content, attachments))
    audio_kwargs = audio.message_fields() if audio else {}
    message = Message(
        conversation_id=conversation.id,
        sender_type=SenderType.USER,
        sender_id=context.id,
        content=content,
        **audio_kwargs,
    )
    await _save_user_message(db, message, attachments)

    await ws_manager.broadcast(
        conversation.id, {"event": "message", "message": _serialize_message(message)}
    )
    if retitled:
        await ws_manager.broadcast(
            conversation.id,
            {
                "event": "conversation_updated",
                "conversation_id": str(conversation.id),
                "title": conversation.title,
            },
        )

    await _maybe_schedule_group_reply(db, conversation, context, message, content, reasoning_effort)
    return message


async def _maybe_schedule_group_reply(
    db: AsyncSession, conversation: Conversation, context: UserContext, message: Message, content: str,
    reasoning_effort: str | None = None,
) -> None:
    """Shared by text and voice messages: schedules the assistant's group reply when the content carries the trigger token."""
    stripped = content.strip()
    if not stripped.lower().startswith(settings.ai_trigger_token.lower()):
        return
    if await is_blocked(context.user):
        await _post_quota_notice(db, conversation, context, message.id)
    else:
        asyncio.create_task(_generate_group_ai_reply(conversation.id, context, message.id, effective_reasoning_effort(reasoning_effort)))


async def _post_quota_notice(db: AsyncSession, conversation: Conversation, context: UserContext, trigger_message_id: uuid.UUID) -> None:
    """The asking user's token quota is used up: answer in the group with a notice instead of running the model."""
    notice = Message(
        conversation_id=conversation.id, sender_type=SenderType.ASSISTANT, reply_to_message_id=trigger_message_id,
        content="سقف مصرف توکن کاربری که این پرسش را فرستاد به پایان رسیده است؛ برای ادامه با مدیر سیستم تماس بگیرید.",
    )
    db.add(notice)
    await db.commit()
    await db.refresh(notice)
    await ws_manager.broadcast(conversation.id, {"event": "message", "message": _serialize_message(notice)})


async def _generate_group_ai_reply(
    conversation_id: uuid.UUID, context: UserContext, trigger_message_id: uuid.UUID, reasoning_effort: str | None = None
) -> None:
    # Runs detached from the request that triggered it, so it needs its own
    # DB session rather than reusing the (by-then-closed) request session.
    # `context` was already built by that request though, and only exposes
    # already-loaded scalar fields (id, role, project/team id lists), so
    # reusing it here across the session boundary is safe.
    async with async_session_factory() as db:
        conversation = await db.get(Conversation, conversation_id)
        if conversation is None:
            return

        await ws_manager.broadcast(
            conversation_id,
            {"event": "assistant_start", "reply_to_message_id": str(trigger_message_id)},
        )

        partial_text: list[str] = []
        seen_artifacts: list[dict] = []
        steps: list[dict] = []

        async def on_agent_event(event: str, data: dict) -> None:
            # Wire-compatible with the client's existing broadcast event names.
            if event == "artifact":
                seen_artifacts.append(data["artifact"])  # delivered with the final message
                return
            if event == "agent_activity":
                turns.record_step(steps, data)
                await ws_manager.broadcast(
                    conversation_id,
                    {
                        "event": "assistant_status",
                        "reply_to_message_id": str(trigger_message_id),
                        **data,
                    },
                )
            else:  # "delta"
                partial_text.append(data["content"])
                await ws_manager.broadcast(
                    conversation_id,
                    {
                        "event": "assistant_delta",
                        "reply_to_message_id": str(trigger_message_id),
                        "delta": data["content"],
                    },
                )

        try:
            result = await _agent_engine.run_agent_loop(db, conversation, context, on_agent_event, reasoning_effort)
            turns.close_steps(steps)
        except Exception:
            logger.exception("Group agent turn failed in conversation %s", conversation_id)
            turns.close_steps(steps, "failed")
            result = _failed_turn_result("".join(partial_text), seen_artifacts)

        assistant_message = Message(
            conversation_id=conversation_id,
            sender_type=SenderType.ASSISTANT,
            content=result.content,
            sources=[s.model_dump() for s in result.citations],
            artifacts=result.artifacts,
            contains_financial=has_financial_artifacts(result.artifacts),
            unverified_numbers=result.unverified_numbers or None,  # persisted so the guard warning survives reloads
            steps=steps,
            reply_to_message_id=trigger_message_id,
        )
        db.add(assistant_message)
        await db.commit()
        await db.refresh(assistant_message)

        await ws_manager.broadcast(
            conversation_id, {"event": "message", "message": _serialize_message(assistant_message)}
        )


# ---------------------------------------------------------------------------
# Voice messages (recorded clip -> speech-to-text -> regular Message)
# ---------------------------------------------------------------------------


class VoiceAudio(NamedTuple):
    """Recording metadata persisted with a voice message; `content` carries the transcript."""

    path: str
    duration_seconds: float
    peaks: list[float]
    transcription_status: str  # completed | failed

    def message_fields(self) -> dict:
        return {
            "audio_path": self.path,
            "audio_duration_seconds": self.duration_seconds,
            "audio_peaks": self.peaks,
            "transcription_status": self.transcription_status,
        }


class VoiceSendOutcome(NamedTuple):
    message: Message
    turn_started: bool
    assistant_message_id: uuid.UUID | None


def _store_voice_file(wav_bytes: bytes) -> str:
    """Writes the clip under `<upload_dir>/voice/` and returns its upload-dir-relative path."""
    voice_dir = Path(settings.upload_dir) / "voice"
    voice_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.wav"
    (voice_dir / name).write_bytes(wav_bytes)
    return f"voice/{name}"


async def send_voice_message(
    db: AsyncSession,
    context: UserContext,
    conversation: Conversation,
    wav_bytes: bytes,
    duration_seconds: float,
    peaks: list[float],
    reasoning_effort: str | None = None,
    attachment_ids: list[uuid.UUID] | None = None,
) -> VoiceSendOutcome:
    """Transcribes a voice clip, saves it as a regular message and starts the AI turn.

    Personal chats always get a turn (every message goes to the AI); group chats follow the text
    rule (only a transcript starting with the trigger token). If transcription fails the clip is
    still saved (`transcription_status="failed"`, empty content) so the sender can retry.
    """
    provider = get_stt_provider()
    audio_path = _store_voice_file(wav_bytes)
    transcript = ""
    transcription_status = "failed"
    try:
        transcript = await provider.transcribe(wav_bytes)
        transcription_status = "completed"
    except Exception:
        # Keep the clip and let the sender retry; a dead STT service must not lose the recording.
        logger.exception("Voice transcription failed in conversation %s", conversation.id)

    if transcription_status == "completed" and not transcript:
        raise BadRequestError("No speech was detected in the recording")

    audio = VoiceAudio(path=audio_path, duration_seconds=duration_seconds, peaks=peaks, transcription_status=transcription_status)

    if conversation.type == ConversationType.PERSONAL:
        attachments = await _pending_attachments(db, context, conversation.id, attachment_ids or [])
        await _auto_title_on_first_message(db, conversation, _title_source(transcript, attachments))
        message = Message(
            conversation_id=conversation.id,
            sender_type=SenderType.USER,
            sender_id=context.id,
            content=transcript,
            **audio.message_fields(),
        )
        await _save_user_message(db, message, attachments)
        if transcription_status != "completed":
            return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)
        try:
            turn = await _spawn_personal_reply(context, conversation.id, conversation.title, message.id, reasoning_effort)
        except ConflictError:
            # Another turn is running; the voice message itself is saved and stays visible.
            return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)
        return VoiceSendOutcome(message=message, turn_started=True, assistant_message_id=turn.message_id)

    message = await post_group_message(
        db, context, conversation, transcript, audio=audio, reasoning_effort=reasoning_effort, attachment_ids=attachment_ids
    )
    return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)


async def retry_transcription(
    db: AsyncSession, context: UserContext, conversation: Conversation, message: Message
) -> VoiceSendOutcome:
    """Re-runs speech-to-text over a stored voice clip whose first attempt failed.

    Only the sender may retry. On success the transcript is saved and broadcast to the group, and
    a personal chat gets its AI turn (unless one is already running — the transcript is kept and
    the client can trigger again with any message)."""
    if message.sender_id != context.id:
        raise ForbiddenError("Only the sender can retry a transcription")
    if not message.audio_path:
        raise BadRequestError("This message has no recording")
    if message.transcription_status == "completed":
        return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)

    provider = get_stt_provider()
    clip = (Path(settings.upload_dir) / message.audio_path).read_bytes()
    transcript = await provider.transcribe(clip, Path(message.audio_path).name)
    if not transcript:
        raise BadRequestError("No speech was detected in the recording")

    message.content = transcript
    message.transcription_status = "completed"
    await db.commit()
    await db.refresh(message)

    if conversation.type == ConversationType.PERSONAL:
        running = turns.get_active_turn(conversation.id) is not None or await turns.has_fresh_generating_reply(db, conversation.id)
        if running:
            return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)
        turn = await _spawn_personal_reply(context, conversation.id, conversation.title, message.id)
        return VoiceSendOutcome(message=message, turn_started=True, assistant_message_id=turn.message_id)

    await ws_manager.broadcast(conversation.id, {"event": "message_updated", "message": _serialize_message(message)})
    await _maybe_schedule_group_reply(db, conversation, context, message, transcript)
    return VoiceSendOutcome(message=message, turn_started=False, assistant_message_id=None)
