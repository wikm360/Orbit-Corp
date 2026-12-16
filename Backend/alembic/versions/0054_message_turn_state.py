"""Assistant replies that outlive the HTTP request: status, stored agent steps, heartbeat.

`status` is `generating` while a personal-chat turn runs in the background (its text/artifacts/steps are checkpointed
into the row), then `completed` / `failed` / `stopped`. Existing rows are `completed`. `steps` keeps the agent trace so
a reloaded conversation can still show what the assistant did. `updated_at` is the checkpoint heartbeat used to detect
turns orphaned by a restart.

Revision ID: 0054_message_turn_state
Revises: 0053_budget_dashboard
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0054_message_turn_state"
down_revision: Union[str, None] = "0053_budget_dashboard"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("status", sa.String(length=16), nullable=False, server_default="completed"))
    op.add_column("messages", sa.Column("steps", pg.JSONB(), nullable=True))
    op.add_column("messages", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_messages_generating", "messages", ["conversation_id"], postgresql_where=sa.text("status = 'generating'")
    )


def downgrade() -> None:
    op.drop_index("ix_messages_generating", table_name="messages")
    op.drop_column("messages", "updated_at")
    op.drop_column("messages", "steps")
    op.drop_column("messages", "status")
