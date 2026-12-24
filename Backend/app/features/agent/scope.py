import uuid

from app.core.dependencies import UserContext
from app.features.chat.models import Conversation, ConversationType


def resolve_retrieval_scope(context: UserContext, conversation: Conversation) -> uuid.UUID | None:
    """Which project's knowledge base (if any) this conversation may *read*, on top of its own ad hoc uploads and the
    user's personal library. Use for read-only tools (documents, files, spreadsheets, published reports).

    A project group chat is always scoped to its own project. A personal chat is scoped only to a project it has
    explicitly linked, and only for as long as the user can still read that project (member, admin, or a
    `projects.read_all` holder for a non-private project) - re-checked here rather than trusted from link time.
    """
    if conversation.type == ConversationType.PROJECT_GROUP:
        return conversation.project_id
    if conversation.linked_project_id is not None and context.can_read_project(conversation.linked_project_id):
        return conversation.linked_project_id
    return None


def resolve_member_scope(context: UserContext, conversation: Conversation) -> uuid.UUID | None:
    """Like `resolve_retrieval_scope` but membership only: for anything tied to project *membership* (project memory,
    read and write). Read-only access (`projects.read_all`) never reaches it."""
    if conversation.type == ConversationType.PROJECT_GROUP:
        return conversation.project_id
    if conversation.linked_project_id is not None and context.is_project_member(conversation.linked_project_id):
        return conversation.linked_project_id
    return None
