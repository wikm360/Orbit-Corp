"""persist the number-guard result on assistant messages (phase 4 of the accounting answer quality plan)

Revision ID: 0045_message_unverified_numbers
Revises: 0044_to_backfill_letter_numbers
Create Date: 2026-12-06

The soft number guard (numbers in the answer absent from every tool output) used to live only in the
`done` SSE frame, so the amber warning vanished on page reload. Storing the list on the assistant
message (`messages.unverified_numbers`) keeps it visible for the life of the chat. NULL/empty = clean;
existing rows stay NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0045_message_unverified_numbers"
down_revision: Union[str, None] = "0044_to_backfill_letter_numbers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("unverified_numbers", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "unverified_numbers")
