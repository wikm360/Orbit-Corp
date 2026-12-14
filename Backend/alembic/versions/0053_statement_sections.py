"""Add statement sections and recalculate income letter totals per type/section."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0053_statement_sections"
down_revision: Union[str, None] = "0052_statement_amount_cumulative"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.add_column(
        "to_statements",
        sa.Column("section", sa.String(length=50), server_default="اجرا", nullable=False),
    )
    op.drop_constraint("uq_to_statement", "to_statements", type_="unique")
    op.create_unique_constraint(
        "uq_to_statement", "to_statements", ["contract_id", "type", "section", "statement_no"]
    )
    previous_to = "(lpad(split_part(previous.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(previous.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(previous.period_to, '/', 3), 2, '0'))"
    current_from = "(lpad(split_part(current.period_from, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_from, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_from, '/', 3), 2, '0'))"
    current_to = "(lpad(split_part(current.period_to, '/', 1), 4, '0') || '/' || lpad(split_part(current.period_to, '/', 2), 2, '0') || '/' || lpad(split_part(current.period_to, '/', 3), 2, '0'))"
    op.execute(sa.text(
        f"UPDATE to_income_registrations AS i SET cumulative_gross_before = COALESCE(("
        f"SELECT SUM(previous.amount) FROM to_statements AS current "
        f"JOIN to_statements AS previous ON previous.contract_id=current.contract_id "
        f"AND previous.type=current.type AND previous.section=current.section AND previous.id<>current.id "
        f"WHERE current.id=i.statement_id AND CASE "
        f"WHEN current.period_from ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"THEN {previous_to} <= {current_from} "
        f"WHEN current.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"AND previous.period_to ~ '^\\d{{4}}/\\d{{1,2}}/\\d{{1,2}}$' "
        f"THEN {previous_to} < {current_to} OR ({previous_to}={current_to} "
        f"AND (previous.created_at,previous.id)<(current.created_at,current.id)) "
        f"ELSE FALSE END),0)"
    ))


def downgrade() -> None:
    op.drop_constraint("uq_to_statement", "to_statements", type_="unique")
    op.create_unique_constraint("uq_to_statement", "to_statements", ["contract_id", "type", "statement_no"])
    op.drop_column("to_statements", "section")
