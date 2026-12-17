"""Repair statement section schema when a database was stamped past revision 0053."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0057_stmt_section_repair"
down_revision: Union[str, None] = "0056_message_turn_state"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("to_statements")}
    if "section" not in columns:
        op.add_column(
            "to_statements",
            sa.Column("section", sa.String(length=50), server_default="اجرا", nullable=False),
        )

    bind = op.get_bind()
    constraints = {
        constraint["name"]: constraint
        for constraint in sa.inspect(bind).get_unique_constraints("to_statements")
        if constraint.get("name")
    }
    current = constraints.get("uq_to_statement")
    expected_columns = ["contract_id", "type", "section", "statement_no"]
    if current and current["column_names"] != expected_columns:
        op.drop_constraint("uq_to_statement", "to_statements", type_="unique")
        current = None
    if current is None:
        op.create_unique_constraint(
            "uq_to_statement", "to_statements", expected_columns
        )


def downgrade() -> None:
    # This repair is conditional: some databases already had the corrected schema.
    # Keeping it on downgrade avoids dropping valid section data from those databases.
    pass
