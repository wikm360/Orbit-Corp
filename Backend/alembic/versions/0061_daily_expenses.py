"""daily expenses: de_batches/de_entries/de_voucher_lines/de_job_events + expense-moein catalog and alias memory

Revision ID: 0061_daily_expenses
Revises: 0060_voice_messages
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0061_daily_expenses"
down_revision: Union[str, None] = "0060_voice_messages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid_pk() -> sa.Column:
    return sa.Column("id", pg.UUID(as_uuid=True), primary_key=True)


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "de_batches",
        _uuid_pk(),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("transcript", sa.Text(), server_default="", nullable=False),
        sa.Column("clips", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("default_project_name", sa.String(500), nullable=True),
        sa.Column("voucher_date", sa.String(10), nullable=True),
        sa.Column("sub_number", sa.String(20), nullable=True),
        sa.Column("header_description", sa.Text(), nullable=True),
        sa.Column("overrides", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("input_total", sa.Numeric(20, 2), server_default="0", nullable=False),
        sa.Column("warnings", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("job_type", sa.String(20), nullable=True),
        sa.Column("job_state", sa.String(20), nullable=True),
        sa.Column("job_progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("job_stage", sa.String(300), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("last_run", pg.JSONB(), nullable=True),
        sa.Column("created_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        _created_at(),
    )
    op.create_table(
        "de_job_events",
        _uuid_pk(),
        sa.Column("batch_id", pg.UUID(as_uuid=True), sa.ForeignKey("de_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(10), server_default="info", nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("detail", pg.JSONB(), server_default="{}", nullable=False),
        _created_at(),
        sa.UniqueConstraint("batch_id", "seq", name="uq_de_job_event_seq"),
    )
    op.create_index("ix_de_job_events_batch_id", "de_job_events", ["batch_id"])
    op.create_table(
        "de_entries",
        _uuid_pk(),
        sa.Column("batch_id", pg.UUID(as_uuid=True), sa.ForeignKey("de_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entry_no", sa.Integer(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("payee_name", sa.String(500), nullable=True),
        sa.Column("payee_norm", sa.String(500), server_default="", nullable=False),
        sa.Column("project_name", sa.String(500), nullable=True),
        sa.Column("project_norm", sa.String(500), server_default="", nullable=False),
        sa.Column("category_text", sa.String(300), nullable=True),
        sa.Column("items", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("vendor", sa.String(300), nullable=True),
        sa.Column("invoice_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("invoice_number", sa.String(60), nullable=True),
        sa.Column("amount", sa.Numeric(20, 2), nullable=True),
        sa.Column("amount_text", sa.Text(), nullable=True),
        sa.Column("entry_date", sa.String(10), nullable=True),
        sa.Column("date_text", sa.Text(), nullable=True),
        sa.Column("doc_number", sa.String(20), nullable=True),
        sa.Column("doc_number_text", sa.Text(), nullable=True),
        sa.Column("expense_moein", sa.String(20), nullable=True),
        sa.Column("expense_source", sa.String(20), nullable=True),
        sa.Column("level4_code", sa.String(20), nullable=True),
        sa.Column("matched_name", sa.String(500), nullable=True),
        sa.Column("match_source", sa.String(20), nullable=True),
        sa.Column("suggested_level4_code", sa.String(20), nullable=True),
        sa.Column("suggested_name", sa.String(500), nullable=True),
        sa.Column("project_code", sa.String(20), nullable=True),
        sa.Column("suggested_project_code", sa.String(20), nullable=True),
        sa.Column("suggested_project_name", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("flags", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("project_candidates", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("confirmed", sa.Boolean(), server_default=sa.false(), nullable=False),
        _created_at(),
    )
    op.create_index("ix_de_entries_batch_id", "de_entries", ["batch_id"])
    op.create_table(
        "de_voucher_lines",
        _uuid_pk(),
        sa.Column("batch_id", pg.UUID(as_uuid=True), sa.ForeignKey("de_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entry_id", pg.UUID(as_uuid=True), sa.ForeignKey("de_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("side", sa.String(6), nullable=False),
        sa.Column("moein_code", sa.String(20), nullable=False),
        sa.Column("level4_code", sa.String(20), nullable=True),
        sa.Column("level5_code", sa.String(20), nullable=True),
        sa.Column("debit", sa.Numeric(20, 2), server_default="0", nullable=False),
        sa.Column("credit", sa.Numeric(20, 2), server_default="0", nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("flags", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("decision_trace", pg.JSONB(), server_default="{}", nullable=False),
        _created_at(),
    )
    op.create_index("ix_de_voucher_lines_batch_id", "de_voucher_lines", ["batch_id"])
    op.create_index("ix_de_voucher_lines_entry_id", "de_voucher_lines", ["entry_id"])
    op.create_table(
        "de_expense_moeins",
        _uuid_pk(),
        sa.Column("sl_code", sa.String(20), nullable=False, unique=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("short_label", sa.String(100), nullable=False),
        sa.Column("l5_kind", sa.String(12), server_default="person", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "de_expense_aliases",
        _uuid_pk(),
        sa.Column("keyword_norm", sa.String(300), nullable=False, unique=True),
        sa.Column("sl_code", sa.String(20), nullable=False),
        sa.Column("confirmed_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("hit_count", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_table("de_expense_aliases")
    op.drop_table("de_expense_moeins")
    op.drop_index("ix_de_voucher_lines_entry_id", table_name="de_voucher_lines")
    op.drop_index("ix_de_voucher_lines_batch_id", table_name="de_voucher_lines")
    op.drop_table("de_voucher_lines")
    op.drop_index("ix_de_entries_batch_id", table_name="de_entries")
    op.drop_table("de_entries")
    op.drop_index("ix_de_job_events_batch_id", table_name="de_job_events")
    op.drop_table("de_job_events")
    op.drop_table("de_batches")
