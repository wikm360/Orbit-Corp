"""volume report analytics (opt-in): weekly expense sheets + income-sheet unit prices

Revision ID: 0034_vr_analytics
Revises: 0033_vr_evm_exclusions
Create Date: 2026-11-21

Additive: `vr_expense_rows` and `vr_line_prices`. Both are written only when `VR_ANALYTICS_ENABLED=true`; the
quantity pipeline's tables and behaviour are untouched (same principle as 0033).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034_vr_analytics"
down_revision: Union[str, None] = "0033_vr_evm_exclusions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vr_expense_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("vr_report_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sheet_name", sa.String(255), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(20), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("code", sa.String(50), nullable=True),
        sa.Column("statuses", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("hours", sa.Numeric(12, 2), nullable=True),
        sa.Column("unit_rate", sa.Numeric(24, 2), nullable=True),
        sa.Column("quantity", sa.Numeric(20, 4), nullable=True),
        sa.Column("cost", sa.Numeric(24, 2), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("cost_kind", sa.String(20), nullable=True),
        sa.Column("headcount", sa.Numeric(10, 2), nullable=True),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("vr_sites.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_vr_expense_rows_report_file_id", "vr_expense_rows", ["report_file_id"])
    op.create_index("ix_vr_expense_rows_site_id", "vr_expense_rows", ["site_id"])

    op.create_table(
        "vr_line_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("vr_report_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sheet_name", sa.String(255), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False, server_default="quantity"),
        sa.Column("unit_price", sa.Numeric(24, 2), nullable=True),
        sa.Column("base_total", sa.Numeric(24, 2), nullable=True),
        sa.Column("adjusted_total", sa.Numeric(24, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("report_file_id", "sheet_name", "row_no", name="uq_vr_line_prices_row"),
    )
    op.create_index("ix_vr_line_prices_report_file_id", "vr_line_prices", ["report_file_id"])


def downgrade() -> None:
    op.drop_index("ix_vr_line_prices_report_file_id", table_name="vr_line_prices")
    op.drop_table("vr_line_prices")
    op.drop_index("ix_vr_expense_rows_site_id", table_name="vr_expense_rows")
    op.drop_index("ix_vr_expense_rows_report_file_id", table_name="vr_expense_rows")
    op.drop_table("vr_expense_rows")
