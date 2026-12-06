"""widen free-text date columns of the technical office module to varchar(20)

Real import files carry shamsi dates with typos longer than 10 chars (e.g.
«11403/10/28») and the module stores values verbatim, so the varchar(10)
columns made the whole statements import fail at commit. Widen period_from/
period_to plus the same-class contract_date/letter_date.
"""

from alembic import op
import sqlalchemy as sa

revision = "0041_to_date_columns_len"
down_revision = "0040_technical_office_seed"
branch_labels = None
depends_on = None

_COLUMNS = [
    ("to_contracts", "contract_date"),
    ("to_statements", "period_from"),
    ("to_statements", "period_to"),
    ("to_income_registrations", "letter_date"),
]


def upgrade() -> None:
    for table, column in _COLUMNS:
        op.alter_column(table, column, type_=sa.String(length=20), existing_type=sa.String(length=10), existing_nullable=True)


def downgrade() -> None:
    # Fails if any stored value is longer than 10 chars — trim data first.
    for table, column in _COLUMNS:
        op.alter_column(table, column, type_=sa.String(length=10), existing_type=sa.String(length=20), existing_nullable=True)
