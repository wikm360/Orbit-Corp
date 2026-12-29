import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text, false, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ConversationType(str, enum.Enum):
    #: Owned by a single user; only they (and org admins, who can see every
    #: conversation) can view or post in it. Every message
    #: goes to the AI (no @-trigger needed). May optionally read from one
    #: project's knowledge base via `linked_project_id`.
    PERSONAL = "personal"
    #: Shared by every member of `project_id`. Anyone in it can post; the AI
    #: only replies when a message is prefixed with the trigger token.
    PROJECT_GROUP = "project_group"


class SenderType(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus(str, enum.Enum):
    """Lifecycle of an assistant reply. Human messages and replies written before this column existed are COMPLETED."""

    #: A personal-chat turn is running server-side; `content`/`artifacts`/`steps` are periodic checkpoints.
    GENERATING = "generating"
    COMPLETED = "completed"
    #: The model/gateway died or the server restarted mid-turn; `content` keeps whatever was produced + an explanation.
    FAILED = "failed"
    #: The user pressed Stop; `content` keeps the partial answer.
    STOPPED = "stopped"


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    type: Mapped[ConversationType] = mapped_column(
        Enum(
            ConversationType,
            name="conversation_type",
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=False,
    )
    # Access-controlling: set only for PROJECT_GROUP. Every member of this
    # project can see and post in the conversation.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    # RAG-source only, not an access grant: set only (optionally) for PERSONAL,
    # by a user attaching one project they belong to as extra context.
    linked_project_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), default="New conversation")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at, Message.id",
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_type: Mapped[SenderType] = mapped_column(
        Enum(SenderType, name="sender_type", values_callable=lambda enum_cls: [e.value for e in enum_cls])
    )
    # Null when sender_type == ASSISTANT.
    sender_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    # Structured evidence attached to an AI reply by tools (e.g. {"type": "sql_result", ...}: exact SQL + rows of a database answer).
    artifacts: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    # True when the reply carries accounting data (figures in `content`, a `sql_result` artifact). Readers without
    # accounting access get a placeholder instead, and the model never sees the content in their history.
    contains_financial: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Soft number-guard result persisted with the reply (numbers >= 4 digits absent from every tool output):
    # keeps the amber warning alive after a page reload, not only during the live SSE turn. Empty/NULL = clean.
    unverified_numbers: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Set on an AI reply to point back at the @-trigger message it answers,
    # so a group chat can show the reply threaded under the right message.
    reply_to_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    # --- Voice messages (all NULL on text messages) ---
    # Clip location relative to `settings.upload_dir` (e.g. "voice/<uuid>.wav"); the content column holds the transcript.
    audio_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    audio_duration_seconds: Mapped[float | None] = mapped_column(nullable=True)
    # Normalised waveform for bubble rendering (list[float], ~48 values in [0, 1]) so every client shows the same shape without decoding the clip.
    audio_peaks: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # completed | failed - whether the STT run over the clip succeeded; NULL for text messages.
    transcription_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # See MessageStatus. Plain string (not a PG enum) so a new state never needs an ALTER TYPE.
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MessageStatus.COMPLETED.value, server_default=MessageStatus.COMPLETED.value
    )
    # Raw agent steps of the turn ([{id, status, tool?, args?, state, timestamp(ms)}]); the client derives labels from them.
    steps: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    # Last checkpoint/heartbeat of a GENERATING reply; a reply whose heartbeat is stale was orphaned (restart/crash).
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    #: Files uploaded into the chat and sent with this message (written by setting `Document.message_id`).
    attachments: Mapped[list["Document"]] = relationship(
        "Document", viewonly=True, lazy="selectin", order_by="Document.created_at, Document.filename"
    )

    __table_args__ = (
        Index("ix_messages_generating", "conversation_id", postgresql_where=text("status = 'generating'")),
    )


class GeneratedFile(Base):
    """A file the assistant built in a chat (Excel). The bytes live under `<upload_dir>/generated/<id>.xlsx`."""

    __tablename__ = "generated_files"

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # What the model asked for (sheets with their source query or rows), so a follow-up can rebuild it with changes.
    spec: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # Set when the chat already held accounting figures when the file was made (see generated_files.needs_accounting).
    requires_accounting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
