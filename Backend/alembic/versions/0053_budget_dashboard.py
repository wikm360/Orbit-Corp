"""Budget upload/versioning and delegated budget-management access.

Revision ID: 0053_budget_dashboard
Revises: 0052_statement_amount_cumulative
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0053_budget_dashboard"
down_revision: Union[str, None] = "0052_statement_amount_cumulative"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("budget_management_access", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("budget_management_access_granted_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("users", sa.Column("budget_management_access_granted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "budget_versions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("approval_date", sa.String(length=10), nullable=True),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.LargeBinary(), nullable=False),
        sa.Column("unit", sa.String(length=32), server_default="million_rial", nullable=False),
        sa.Column("annual_metrics", pg.JSONB(), nullable=False),
        sa.Column("validation", pg.JSONB(), nullable=False),
        sa.Column("uploaded_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("fiscal_year", "version_number", name="uq_budget_version_year_number"),
    )
    op.create_index("ix_budget_versions_fiscal_year", "budget_versions", ["fiscal_year"])
    op.create_index("ix_budget_versions_status", "budget_versions", ["status"])
    op.create_table(
        "budget_lines",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("version_id", pg.UUID(as_uuid=True), sa.ForeignKey("budget_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("annual_amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("source_sheet", sa.String(length=64), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.UniqueConstraint("version_id", "category_key", name="uq_budget_line_version_category"),
    )
    op.create_index("ix_budget_lines_version_id", "budget_lines", ["version_id"])


def downgrade() -> None:
    op.drop_index("ix_budget_lines_version_id", table_name="budget_lines")
    op.drop_table("budget_lines")
    op.drop_index("ix_budget_versions_status", table_name="budget_versions")
    op.drop_index("ix_budget_versions_fiscal_year", table_name="budget_versions")
    op.drop_table("budget_versions")
    op.drop_column("users", "budget_management_access_granted_at")
    op.drop_column("users", "budget_management_access_granted_by")
    op.drop_column("users", "budget_management_access")
