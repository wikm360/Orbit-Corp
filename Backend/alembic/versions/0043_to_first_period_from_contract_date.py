"""first statement of a type gets the contract date as «از تاریخ»

Follows 0042: rows left with `period_from` NULL (the first statement of each
contract+type group, and only those whose تا تاریخ is a valid date) take their
contract's `contract_date` when that column holds a valid date. Rows without a
valid contract date stay NULL.
"""

from alembic import op
import re
import sqlalchemy as sa

revision = "0043_to_first_period_contract"
down_revision = "0042_to_period_from_previous"
branch_labels = None
depends_on = None


def _valid(value: str | None) -> bool:
    if not value:
        return False
    match = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", str(value).strip())
    return bool(match) and 1300 <= int(match.group(1)) <= 1500


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT s.id AS id, c.contract_date AS contract_date "
            "FROM to_statements s JOIN to_contracts c ON c.id = s.contract_id "
            "WHERE s.period_from IS NULL AND s.period_to IS NOT NULL"
        )
    ).fetchall()
    for row in rows:
        if _valid(row.contract_date):
            bind.execute(
                sa.text("UPDATE to_statements SET period_from = :period_from WHERE id = :id"),
                {"period_from": str(row.contract_date).strip(), "id": str(row.id)},
            )


def downgrade() -> None:
    # Data revert is not attempted: the pre-0043 NULLs are indistinguishable from
    # intentionally empty from-dates.
    pass
