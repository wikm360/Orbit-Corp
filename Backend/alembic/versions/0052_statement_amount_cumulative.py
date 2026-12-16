"""Base cumulative income-letter totals on earlier same-type statements.

Previously the letter snapshot summed only FINAL income registrations. The office
workflow expects the gross amounts of prior statements, regardless of finality.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0052_statement_amount_cumulative"
down_revision: Union[str, None] = "0051_rahkaran_backup_sync"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Jalali dates are not Gregorian dates: e.g. 1405/04/31 is valid. Compare
    # normalized year/month/day strings, matching service._period_sort_key.
    previous_to = "(lpad(split_part(previous.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(previous.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(previous.period_to, '/', 3), 2, '0'))"
    current_from = "(lpad(split_part(current.period_from, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_from, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_from, '/', 3), 2, '0'))"
    current_to = "(lpad(split_part(current.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_to, '/', 3), 2, '0'))"
    op.execute(
        sa.text(
            f"UPDATE to_income_registrations AS i "
            f"SET cumulative_gross_before = COALESCE(("
            f" SELECT SUM(previous.amount) "
            f" FROM to_statements AS current "
            f" JOIN to_statements AS previous "
            f"   ON previous.contract_id = current.contract_id "
            f"  AND previous.type = current.type "
            f"  AND previous.id <> current.id "
            f" WHERE current.id = i.statement_id "
            f"   AND CASE "
            f"     WHEN current.period_from ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
            f"      AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
            f"     THEN {previous_to} <= {current_from} "
            f"     WHEN current.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
            f"      AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
            f"     THEN {previous_to} < {current_to} "
            f"       OR ({previous_to} = {current_to} "
            f"           AND (previous.created_at, previous.id) < (current.created_at, current.id)) "
            f"     ELSE FALSE "
            f"   END"
            f"), 0)"
        )
    )


def downgrade() -> None:
    # Old snapshots cannot be reconstructed reliably once replaced.
    pass
