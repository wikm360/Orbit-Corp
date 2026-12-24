import uuid

from sqlalchemy import ColumnElement, or_

from app.features.documents.models import Document, DocumentStatus


def accessible_documents_filter(
    project_id: uuid.UUID | None,
    conversation_id: uuid.UUID,
) -> ColumnElement[bool]:
    """SQLAlchemy filter expression: only documents visible from the current chat.

    Every document belongs to exactly one scope, so visibility is exactly:
    - files uploaded into *this* conversation, or
    - the project knowledge base of the conversation's project (if any).

    Nothing else - in particular, files uploaded to a different conversation
    are never visible here, even to the same user.
    """
    conditions = [Document.conversation_id == conversation_id]
    if project_id is not None:
        conditions.append(Document.project_id == project_id)
    return (Document.status == DocumentStatus.READY) & or_(*conditions)


def project_documents_filter(project_id: uuid.UUID) -> ColumnElement[bool]:
    """Filter for the project file manager's content search (no conversation involved): READY documents of this project.

    Same rule as `accessible_documents_filter` for the project knowledge base. The caller has already proven project
    membership (`require_project_access`); conversation uploads are never included."""
    return (Document.status == DocumentStatus.READY) & (Document.project_id == project_id)
