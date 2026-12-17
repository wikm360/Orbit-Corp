"""Manual monthly inputs of the budget dashboard (headcount, unrecorded operating revenue/expense).

Revision ID: 0058_budget_period_inputs
Revises: 0057_stmt_section_repair
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0058_budget_period_inputs"
down_revision: Union[str, None] = "0057_stmt_section_repair"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "budget_period_inputs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_month", sa.Integer(), nullable=False),
        sa.Column("headcount", sa.Integer(), nullable=True),
        sa.Column("unrecorded_operating_revenue", sa.Numeric(24, 4), server_default="0", nullable=False),
        sa.Column("unrecorded_operating_expense", sa.Numeric(24, 4), server_default="0", nullable=False),
        sa.Column("updated_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("fiscal_year", "fiscal_month", name="uq_budget_period_input_year_month"),
        sa.CheckConstraint("fiscal_month BETWEEN 1 AND 12", name="ck_budget_period_input_month"),
    )
    op.create_index("ix_budget_period_inputs_fiscal_year", "budget_period_inputs", ["fiscal_year"])


def downgrade() -> None:
    op.drop_index("ix_budget_period_inputs_fiscal_year", table_name="budget_period_inputs")
    op.drop_table("budget_period_inputs")
