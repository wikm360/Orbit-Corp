"""daily expenses: debit level-5 = the VENDOR account when one is spoken; voucher date comes from the Rahkaran ledger

de_entries.vendor_code / vendor_matched_name — Rahkaran account of the shop/vendor the invoice belongs to.
de_batches.rahkaran_last_date — jalali date of the latest voucher in Rahkaran (the new voucher is dated with it).

Revision ID: 0065_de_vendor_ledger_date
Revises: 0064_scoped_presets
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0065_de_vendor_ledger_date"
down_revision: Union[str, None] = "0064_scoped_presets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("de_entries", sa.Column("vendor_code", sa.String(20), nullable=True))
    op.add_column("de_entries", sa.Column("vendor_matched_name", sa.String(500), nullable=True))
    op.add_column("de_batches", sa.Column("rahkaran_last_date", sa.String(10), nullable=True))


def downgrade() -> None:
    op.drop_column("de_batches", "rahkaran_last_date")
    op.drop_column("de_entries", "vendor_matched_name")
    op.drop_column("de_entries", "vendor_code")
