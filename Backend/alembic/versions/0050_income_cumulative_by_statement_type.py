"""Rebuild income cumulative snapshots per contract and statement type.

Existing `cumulative_gross_before` values included FINAL incomes of every type
under the contract. Recalculate them within each (contract, statement type)
group so future letter renders use the correct historical totals.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0050_income_cumulative_by_statement_type"
down_revision: Union[str, None] = "0049_daily_payments_access"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _backfill(bind) -> None:
    bind.execute(
        sa.text(
            "WITH corrected AS ("
            " SELECT i.id, COALESCE("
            "   SUM(CASE WHEN i.workflow_status::text = 'final' THEN i.gross_amount ELSE 0 END) OVER ("
            "     PARTITION BY s.contract_id, s.type "
            "     ORDER BY i.created_at, i.letter_no NULLS LAST, i.id "
            "     ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING"
            "   ), 0) AS cumulative_before"
            " FROM to_income_registrations AS i "
            " JOIN to_statements AS s ON s.id = i.statement_id"
            ") "
            "UPDATE to_income_registrations AS i "
            "SET cumulative_gross_before = corrected.cumulative_before "
            "FROM corrected "
            "WHERE i.id = corrected.id "
            "  AND i.cumulative_gross_before IS DISTINCT FROM corrected.cumulative_before"
        )
    )


def upgrade() -> None:
    _backfill(op.get_bind())


def downgrade() -> None:
    # The original mixed-type snapshots cannot be reconstructed after this correction.
    pass
