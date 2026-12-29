"""add a single replaceable attachment to each technical-office income

Revision ID: 0068_to_income_attachments
Revises: 0067_shared_document_library
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0068_to_income_attachments"
down_revision: Union[str, None] = "0067_shared_document_library"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("to_income_registrations", sa.Column("attachment_path", sa.Text(), nullable=True))
    op.add_column("to_income_registrations", sa.Column("attachment_name", sa.String(length=500), nullable=True))
    op.add_column("to_income_registrations", sa.Column("attachment_content_type", sa.String(length=200), nullable=True))
    op.add_column("to_income_registrations", sa.Column("attachment_size", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("to_income_registrations", "attachment_size")
    op.drop_column("to_income_registrations", "attachment_content_type")
    op.drop_column("to_income_registrations", "attachment_name")
    op.drop_column("to_income_registrations", "attachment_path")
