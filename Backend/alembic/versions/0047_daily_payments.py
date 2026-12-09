"""daily payments module: dp_batches, dp_rows, dp_voucher_lines, dp_project_codes, dp_person_aliases"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, ENUM, JSONB

sa.Enum = ENUM  # PostgreSQL named enums must reuse the types created above.

revision = "0047_daily_payments"
down_revision = "0046_vr_phase1_completion"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    sa.Enum("draft", "processing", "ready", "failed", name="dp_batch_status").create(bind, checkfirst=True)
    op.create_table(
        "dp_batches",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("status", sa.Enum(name="dp_batch_status", create_type=False), nullable=False, server_default="draft"),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("input_total", sa.Numeric(20, 2), nullable=False),
        sa.Column("file_total", sa.Numeric(20, 2)),
        sa.Column("warnings", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_by", UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_dp_batches_content_hash", "dp_batches", ["content_hash"])
    op.create_table(
        "dp_rows",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("batch_id", UUID(as_uuid=True), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("sheet_name", sa.String(200), nullable=False),
        sa.Column("raw_name", sa.Text(), nullable=False),
        sa.Column("name_norm", sa.String(500), nullable=False),
        sa.Column("project_name", sa.String(500), nullable=False),
        sa.Column("project_name_norm", sa.String(500), nullable=False),
        sa.Column("voucher_date", sa.String(10), nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("deposited", sa.Numeric(20, 2)),
        sa.Column("level4_code", sa.String(20)),
        sa.Column("matched_name", sa.String(500)),
        sa.Column("match_source", sa.String(20)),
        sa.Column("suggested_level4_code", sa.String(20)),
        sa.Column("suggested_name", sa.String(500)),
        sa.Column("sheba", sa.String(40)),
        sa.Column("description", sa.Text()),
        sa.Column("flags", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["dp_batches.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_dp_rows_batch_id", "dp_rows", ["batch_id"])
    op.create_table(
        "dp_voucher_lines",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("batch_id", UUID(as_uuid=True), nullable=False),
        sa.Column("row_id", UUID(as_uuid=True), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("moein_code", sa.String(20), nullable=False),
        sa.Column("level4_code", sa.String(20)),
        sa.Column("level5_code", sa.String(20)),
        sa.Column("debit", sa.Numeric(20, 2), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("sheba", sa.String(40)),
        sa.Column("flags", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("decision_trace", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["dp_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["row_id"], ["dp_rows.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_dp_voucher_lines_batch_id", "dp_voucher_lines", ["batch_id"])
    op.create_index("ix_dp_voucher_lines_row_id", "dp_voucher_lines", ["row_id"])
    op.create_table(
        "dp_project_codes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_name_norm", sa.String(500), nullable=False, unique=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "dp_person_aliases",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("alias_norm", sa.String(500), nullable=False, unique=True),
        sa.Column("level4_code", sa.String(20), nullable=False),
        sa.Column("person_name", sa.String(500), nullable=False),
        sa.Column("confirmed_by", UUID(as_uuid=True)),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["confirmed_by"], ["users.id"], ondelete="SET NULL"),
    )


def downgrade():
    op.drop_table("dp_person_aliases")
    op.drop_table("dp_project_codes")
    op.drop_index("ix_dp_voucher_lines_row_id", table_name="dp_voucher_lines")
    op.drop_index("ix_dp_voucher_lines_batch_id", table_name="dp_voucher_lines")
    op.drop_table("dp_voucher_lines")
    op.drop_index("ix_dp_rows_batch_id", table_name="dp_rows")
    op.drop_table("dp_rows")
    op.drop_index("ix_dp_batches_content_hash", table_name="dp_batches")
    op.drop_table("dp_batches")
    sa.Enum(name="dp_batch_status").drop(op.get_bind(), checkfirst=True)
