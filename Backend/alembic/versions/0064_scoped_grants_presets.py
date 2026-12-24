"""scoped capability grants (project/team) + access presets

Revision ID: 0064_scoped_presets
Revises: 0063_flags_to_caps
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0064_scoped_presets"
down_revision: Union[str, None] = "0063_flags_to_caps"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NIL = "'00000000-0000-0000-0000-000000000000'::uuid"


def upgrade() -> None:
    op.add_column("user_capabilities", sa.Column("scope_type", sa.String(16), nullable=True))
    op.add_column("user_capabilities", sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.drop_constraint("uq_user_capability", "user_capabilities", type_="unique")
    op.execute(
        f"CREATE UNIQUE INDEX uq_user_capability_scope ON user_capabilities "
        f"(user_id, capability, coalesce(scope_type, ''), coalesce(scope_id, {_NIL}))"
    )
    op.create_table(
        "access_presets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("capabilities", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("access_presets")
    op.execute("DELETE FROM user_capabilities WHERE scope_type IS NOT NULL")
    op.execute("DROP INDEX IF EXISTS uq_user_capability_scope")
    op.create_unique_constraint("uq_user_capability", "user_capabilities", ["user_id", "capability"])
    op.drop_column("user_capabilities", "scope_id")
    op.drop_column("user_capabilities", "scope_type")
