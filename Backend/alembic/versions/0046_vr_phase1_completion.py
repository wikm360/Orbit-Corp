"""Phase-1 completion: company visual master data (`color`, `logo_url`) and auto-generated weekly executive pack (`vr_weekly_packs`).

Revision ID: 0046_vr_phase1_completion
Revises: 0045_message_unverified_numbers
Create Date: 2026-12-08

- `vr_companies.color` & `vr_companies.logo_url`: moves company brand colors and logo paths out of hardcoded frontend
  tables into database master data (NULL keeps the frontend fallback so existing companies stay styled).
- `vr_weekly_packs`: stores generation status, trigger (`auto` on READY/PUBLISHED or `manual`), relative paths to the
  cached Persian management PDF and multi-sheet summary XLSX under `UPLOAD_DIR`, and `files_snapshot` recording the
  exact receipt timestamp of every source file used.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID as pgUUID

revision: str = "0046_vr_phase1_completion"
down_revision: Union[str, None] = "0045_message_unverified_numbers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vr_companies", sa.Column("color", sa.String(length=20), nullable=True))
    op.add_column("vr_companies", sa.Column("logo_url", sa.String(length=500), nullable=True))
    op.create_table(
        "vr_weekly_packs",
        sa.Column("id", pgUUID(as_uuid=True), primary_key=True),
        sa.Column("report_id", pgUUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="generating"),
        sa.Column("trigger", sa.String(length=16), nullable=False, server_default="manual"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pdf_path", sa.String(length=500), nullable=True),
        sa.Column("xlsx_path", sa.String(length=500), nullable=True),
        sa.Column("files_snapshot", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["vr_reports.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("report_id", name="uq_vr_weekly_packs_report"),
    )


def downgrade() -> None:
    op.drop_table("vr_weekly_packs")
    op.drop_column("vr_companies", "logo_url")
    op.drop_column("vr_companies", "color")
