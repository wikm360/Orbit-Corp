"""Per-file site overrides confirmed in the review-ahead step.

Revision ID: 0036_vr_site_overrides
Revises: 0035_vr_expense_code_text
Create Date: 2026-11-28

Before a report runs, the operator maps each extracted site name of a file onto an existing site (or
"new"); the mapping is keyed by the file's own name_norm values and consumed by pipeline._parse_files.
Unknown keys are ignored, so a re-selected file can never crash a run.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0036_vr_site_overrides"
down_revision: Union[str, None] = "0035_vr_expense_code_text"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "vr_report_files",
        sa.Column("site_overrides", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("vr_report_files", "site_overrides")
