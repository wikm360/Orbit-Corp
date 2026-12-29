import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.features.agent.schemas import SourceCitation  # noqa: F401 - re-exported for existing importers
from app.features.chat.models import ConversationType, SenderType
from app.features.documents.models import DocumentStatus

ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]


#: Upper bound of files sent with one message (a folder upload can be large).
MAX_MESSAGE_ATTACHMENTS = 1000


class MessageAttachment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    status: DocumentStatus
    error_message: str | None = None
    created_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sender_type: SenderType
    sender_id: uuid.UUID | None
    content: str
    sources: list[SourceCitation]
    artifacts: list[dict] = []
    attachments: list[MessageAttachment] = []
    contains_financial: bool = False
    # Numbers >=4 digits the answer contains but no tool output does (soft number guard); None = clean.
    unverified_numbers: list[str] | None = None
    reply_to_message_id: uuid.UUID | None
    created_at: datetime
    # generating | completed | failed | stopped. A generating reply carries the partial text produced so far.
    status: str = "completed"
    # Raw agent steps of the turn (see Message.steps); None for human messages and replies from before steps were stored.
    steps: list[dict] | None = None
    # --- Voice messages (all None on text messages); content holds the transcript. ---
    audio_path: str | None = None
    audio_duration_seconds: float | None = None
    audio_peaks: list[float] | None = None
    transcription_status: str | None = None

    @field_validator("status", mode="before")
    @classmethod
    def _default_status(cls, value):
        # A Message that was never flushed has no server default applied yet.
        return value or "completed"


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: ConversationType
    project_id: uuid.UUID | None
    linked_project_id: uuid.UUID | None
    created_by: uuid.UUID | None
    title: str
    created_at: datetime
    # True while the assistant is still answering in this conversation (set by the list endpoint only).
    has_active_turn: bool = False


class ConversationDetail(ConversationRead):
    messages: list[MessageRead]


class ConversationCreate(BaseModel):
    type: ConversationType
    project_id: uuid.UUID | None = None
    linked_project_id: uuid.UUID | None = None
    title: str | None = None

    @model_validator(mode="after")
    def _validate_scope(self) -> "ConversationCreate":
        if self.type == ConversationType.PROJECT_GROUP:
            if self.project_id is None:
                raise ValueError("project_id is required for a project_group conversation")
            if self.linked_project_id is not None:
                raise ValueError("linked_project_id only applies to personal conversations")
        else:
            if self.project_id is not None:
                raise ValueError("project_id only applies to project_group conversations")
        return self


class ConversationUpdate(BaseModel):
    """`title` can be changed on any conversation - group or personal - and
    is left untouched if omitted. `linked_project_id` only applies to
    personal conversations; it's required (but nullable) so the caller must
    be explicit about attaching vs. clearing it, rather than an omitted
    field silently clearing it - a group conversation's PATCH must still
    send it as `null`.
    """

    linked_project_id: uuid.UUID | None
    title: str | None = None


class ChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    message: str = ""
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_MESSAGE_ATTACHMENTS)
    reasoning_effort: ReasoningEffort | None = None

    @model_validator(mode="after")
    def _has_content(self) -> "ChatRequest":
        if not self.message.strip() and not self.attachment_ids:
            raise ValueError("A message needs text or at least one attachment")
        return self


class GroupMessageCreate(BaseModel):
    content: str = ""
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_MESSAGE_ATTACHMENTS)
    reasoning_effort: ReasoningEffort | None = None

    @model_validator(mode="after")
    def _has_content(self) -> "GroupMessageCreate":
        if not self.content.strip() and not self.attachment_ids:
            raise ValueError("A message needs text or at least one attachment")
        return self


class VoiceMessageResponse(BaseModel):
    """Result of posting a voice message: the persisted message (transcript inside) plus,
    for personal chats, whether the assistant's turn started and which reply to attach to."""
    message: MessageRead
    turn_started: bool
    assistant_message_id: uuid.UUID | None = None
