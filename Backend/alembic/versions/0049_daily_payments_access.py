"""delegated daily-payments access: users.daily_payments_access*

Revision ID: 0049_daily_payments_access
Revises: 0048_dp_jobs
Create Date: 2026-12-10

Additive. `/daily-payments` used to ride on `accounting_access`; it now has its own flag, granted by a super admin,
fully independent (no backfill — holders of `accounting_access` do NOT get it automatically). Super admins always have it.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0049_daily_payments_access"
down_revision: Union[str, None] = "0048_dp_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("daily_payments_access", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column(
        "users",
        sa.Column("daily_payments_access_granted_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("users", sa.Column("daily_payments_access_granted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "daily_payments_access_granted_at")
    op.drop_column("users", "daily_payments_access_granted_by")
    op.drop_column("users", "daily_payments_access")
