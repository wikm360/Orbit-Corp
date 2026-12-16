"""Persist Rahkaran SMB sync and restore history for admin visibility."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0054_rahkaran_backup_sync"
down_revision: Union[str, None] = "0053_statement_sections"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rahkaran_backup_sync_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("discovered_full", sa.String(length=512), nullable=True),
        sa.Column("discovered_diff", sa.String(length=512), nullable=True),
        sa.Column("selected_full", sa.String(length=512), nullable=True),
        sa.Column("selected_diff", sa.String(length=512), nullable=True),
        sa.Column("backup_timestamp", sa.String(length=14), nullable=True),
        sa.Column("downloaded_files", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("restored_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_rahkaran_backup_sync_runs_status", "rahkaran_backup_sync_runs", ["status"])
    op.create_index("ix_rahkaran_backup_sync_runs_started_at", "rahkaran_backup_sync_runs", ["started_at"])
    op.create_index("ix_rahkaran_backup_sync_runs_restored_at", "rahkaran_backup_sync_runs", ["restored_at"])


def downgrade() -> None:
    op.drop_index("ix_rahkaran_backup_sync_runs_restored_at", table_name="rahkaran_backup_sync_runs")
    op.drop_index("ix_rahkaran_backup_sync_runs_started_at", table_name="rahkaran_backup_sync_runs")
    op.drop_index("ix_rahkaran_backup_sync_runs_status", table_name="rahkaran_backup_sync_runs")
    op.drop_table("rahkaran_backup_sync_runs")
