"""link a chat upload to the message it was sent with

Revision ID: 0069_message_attachments
Revises: 0068_to_income_attachments
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0069_message_attachments"
down_revision: Union[str, None] = "0068_to_income_attachments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_documents_message_id", "documents", "messages", ["message_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_documents_message_id", "documents", ["message_id"])
    # Existing chat uploads: attach each to the first message its uploader sent after uploading it (that is how the old
    # composer was used: upload, wait, then ask). A file with no later message stays unsent.
    op.execute(
        """
        UPDATE documents AS d
        SET message_id = (
            SELECT m.id FROM messages AS m
            WHERE m.conversation_id = d.conversation_id
              AND m.sender_type = 'user'
              AND m.sender_id IS NOT DISTINCT FROM d.uploaded_by
              AND m.created_at >= d.created_at
            ORDER BY m.created_at, m.id
            LIMIT 1
        )
        WHERE d.conversation_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_documents_message_id", table_name="documents")
    op.drop_constraint("fk_documents_message_id", "documents", type_="foreignkey")
    op.drop_column("documents", "message_id")
