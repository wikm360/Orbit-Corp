"""daily payments jobs: progress/stage/cancel columns, dp_job_events log, 'cancelled' status value"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "0048_dp_jobs"
down_revision = "0047_daily_payments"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE dp_batch_status ADD VALUE IF NOT EXISTS 'cancelled'")
    op.add_column("dp_batches", sa.Column("job_type", sa.String(20)))
    op.add_column("dp_batches", sa.Column("job_state", sa.String(20)))
    op.add_column("dp_batches", sa.Column("job_progress", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("dp_batches", sa.Column("job_stage", sa.String(300)))
    op.add_column("dp_batches", sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("dp_batches", sa.Column("last_run", JSONB))
    op.create_table(
        "dp_job_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("batch_id", UUID(as_uuid=True), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(10), nullable=False, server_default="info"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("detail", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["dp_batches.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("batch_id", "seq", name="uq_dp_job_event_seq"),
    )
    op.create_index("ix_dp_job_events_batch_id", "dp_job_events", ["batch_id"])


def downgrade():
    # Removing an enum value is not possible; the downgrade only drops the new structures.
    op.drop_index("ix_dp_job_events_batch_id", table_name="dp_job_events")
    op.drop_table("dp_job_events")
    op.drop_column("dp_batches", "last_run")
    op.drop_column("dp_batches", "cancel_requested")
    op.drop_column("dp_batches", "job_stage")
    op.drop_column("dp_batches", "job_progress")
    op.drop_column("dp_batches", "job_state")
    op.drop_column("dp_batches", "job_type")
