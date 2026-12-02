"""Store accounting-database result rows server-side (phase 3 of the accounting answer quality plan).

Revision ID: 0037_db_query_result_rows
Revises: 0036_vr_site_overrides
Create Date: 2026-11-30

The UI shows the first rows of a result and the model sees even fewer; the rest was reachable only by
re-running the export SQL. Storing the fetched rows once (capped by RAHKARAN_DB_MAX_ROWS, TTL-managed) lets
the model inspect the WHOLE result (inspect_accounting_result: profile / pages / value counts), the client
page through rows without re-executing anything, and derived results survive the turn.
Expired rows are deleted opportunistically on insert.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP

revision: str = "0037_db_query_result_rows"
down_revision: Union[str, None] = "0036_vr_site_overrides"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "db_query_results",
        sa.Column("query_log_id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("columns", JSONB(), nullable=False),
        sa.Column("rows", JSONB(), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=True),
        sa.Column("expires_at", TIMESTAMP(timezone=True), nullable=False, index=True),
        sa.ForeignKeyConstraint(["query_log_id"], ["db_query_logs.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    op.drop_table("db_query_results")
