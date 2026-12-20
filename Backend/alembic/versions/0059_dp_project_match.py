"""daily payments: project-match provenance (dp_project_codes.source/matched_title) + dp_rows.project_candidates

Revision ID: 0059_dp_project_match
Revises: 0058_budget_period_inputs
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0059_dp_project_match"
down_revision: Union[str, None] = "0058_budget_period_inputs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("dp_project_codes", sa.Column("source", sa.String(20), server_default="manual", nullable=False))
    op.add_column("dp_project_codes", sa.Column("matched_title", sa.String(500), nullable=True))
    op.add_column("dp_rows", sa.Column("project_candidates", pg.JSONB(), server_default="[]", nullable=False))


def downgrade() -> None:
    op.drop_column("dp_rows", "project_candidates")
    op.drop_column("dp_project_codes", "matched_title")
    op.drop_column("dp_project_codes", "source")
