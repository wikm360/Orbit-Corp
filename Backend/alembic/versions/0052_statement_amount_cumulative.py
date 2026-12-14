"""Base cumulative income-letter totals on earlier same-type statements.

Previously the letter snapshot summed only FINAL income registrations. The office
workflow expects the gross amounts of prior statements, regardless of finality.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0052_statement_amount_cumulative"
down_revision: Union[str, None] = "0050_income_stmt_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE to_income_registrations AS i "
            "SET cumulative_gross_before = COALESCE(("
            " SELECT SUM(previous.amount) "
            " FROM to_statements AS current "
            " JOIN to_statements AS previous "
            "   ON previous.contract_id = current.contract_id "
            "  AND previous.type = current.type "
            "  AND previous.id <> current.id "
            " WHERE current.id = i.statement_id "
            "   AND CASE "
            "     WHEN current.period_from ~ '^\\d{4}/\\d{1,2}/\\d{1,2}$' "
            "      AND previous.period_to ~ '^\\d{4}/\\d{1,2}/\\d{1,2}$' "
            "     THEN to_date(previous.period_to, 'YYYY/MM/DD') <= to_date(current.period_from, 'YYYY/MM/DD') "
            "     WHEN current.period_to ~ '^\\d{4}/\\d{1,2}/\\d{1,2}$' "
            "      AND previous.period_to ~ '^\\d{4}/\\d{1,2}/\\d{1,2}$' "
            "     THEN to_date(previous.period_to, 'YYYY/MM/DD') < to_date(current.period_to, 'YYYY/MM/DD') "
            "       OR (to_date(previous.period_to, 'YYYY/MM/DD') = to_date(current.period_to, 'YYYY/MM/DD') "
            "           AND (previous.created_at, previous.id) < (current.created_at, current.id)) "
            "     ELSE FALSE "
            "   END"
            "), 0)"
        )
    )


def downgrade() -> None:
    # Old snapshots cannot be reconstructed reliably once replaced.
    pass
