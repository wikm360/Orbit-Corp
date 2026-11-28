"""Preserve complete source text in weekly expense machine codes.

Revision ID: 0035_vr_expense_code_text
Revises: 0034_vr_analytics
Create Date: 2026-11-22

Some source workbooks expose a long or OCR-merged value in the machine-code cell.
Keep the extracted source text instead of failing the whole analytics backfill.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0035_vr_expense_code_text"
down_revision: Union[str, None] = "0034_vr_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "vr_expense_rows",
        "code",
        existing_type=sa.String(length=50),
        type_=sa.Text(),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.execute(
        """DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM vr_expense_rows WHERE length(code) > 50) THEN
                RAISE EXCEPTION 'Cannot narrow vr_expense_rows.code: values exceed 50 characters';
            END IF;
        END $$;"""
    )
    op.alter_column(
        "vr_expense_rows",
        "code",
        existing_type=sa.Text(),
        type_=sa.String(length=50),
        existing_nullable=True,
    )
