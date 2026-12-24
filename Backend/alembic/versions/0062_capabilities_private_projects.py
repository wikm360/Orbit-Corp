"""generic user capabilities table + projects.is_private

Revision ID: 0062_capabilities
Revises: 0061_daily_expenses
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0062_capabilities"
down_revision: Union[str, None] = "0061_daily_expenses"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_capabilities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("capability", sa.String(64), nullable=False),
        sa.Column("granted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "capability", name="uq_user_capability"),
    )
    op.create_index("ix_user_capabilities_user_id", "user_capabilities", ["user_id"])
    # Existing projects stay "public" (readable by holders of projects.read_all); the grant itself is a deliberate admin act.
    op.add_column("projects", sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("projects", "is_private")
    op.drop_index("ix_user_capabilities_user_id", table_name="user_capabilities")
    op.drop_table("user_capabilities")
