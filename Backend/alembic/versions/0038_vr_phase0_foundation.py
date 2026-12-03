"""Phase-0 data foundation of the weekly monitoring platform (فاز ۰).

Revision ID: 0038_vr_phase0_foundation
Revises: 0037_db_query_result_rows
Create Date: 2026-12-03

- `vr_sites.project_code`: the stable cross-file project code («کد پروژه واحد») — the display name may drift,
  the code may not; unique per company.
- `vr_line_prices.description/unit/quantity`: self-contained row text (audit A2) so a price without a matching
  quantity line still shows what it prices, no longer dependent on the join to `vr_lines`.
- `vr_expense_rows.raw_site_name`: the sheet title's site text kept verbatim even when no site matched (audit A5).
- `vr_raw_sheets`: raw grid of every sheet of a file (opt-in analytics pass) so future parsers can read old files
  again without re-uploading them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID as pgUUID

revision: str = "0038_vr_phase0_foundation"
down_revision: Union[str, None] = "0037_db_query_result_rows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vr_sites", sa.Column("project_code", sa.String(length=50), nullable=True))
    op.create_index("ix_vr_sites_project_code", "vr_sites", ["project_code"])
    op.create_unique_constraint("uq_vr_sites_company_code", "vr_sites", ["company_id", "project_code"])
    op.add_column("vr_line_prices", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("vr_line_prices", sa.Column("unit", sa.String(length=200), nullable=True))
    op.add_column("vr_line_prices", sa.Column("quantity", sa.Numeric(20, 4), nullable=True))
    op.add_column("vr_expense_rows", sa.Column("raw_site_name", sa.Text(), nullable=True))
    op.create_table(
        "vr_raw_sheets",
        sa.Column("id", pgUUID(as_uuid=True), primary_key=True),
        sa.Column("report_file_id", pgUUID(as_uuid=True), nullable=False, index=True),
        sa.Column("sheet_name", sa.String(length=255), nullable=False),
        sa.Column("probe_kind", sa.String(length=20), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("col_count", sa.Integer(), nullable=False),
        sa.Column("rows", JSONB(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["report_file_id"], ["vr_report_files.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("report_file_id", "sheet_name", name="uq_vr_raw_sheets_sheet"),
    )


def downgrade() -> None:
    op.drop_table("vr_raw_sheets")
    op.drop_column("vr_expense_rows", "raw_site_name")
    op.drop_column("vr_line_prices", "quantity")
    op.drop_column("vr_line_prices", "unit")
    op.drop_column("vr_line_prices", "description")
    op.drop_constraint("uq_vr_sites_company_code", "vr_sites", type_="unique")
    op.drop_index("ix_vr_sites_project_code", table_name="vr_sites")
    op.drop_column("vr_sites", "project_code")
