"""copy the six legacy users.*_access flags into user_capabilities

The legacy columns stay (dual-written by admin.service.set_capability and still honoured by User.has_capability) so a code
rollback is safe; drop them in a later migration once nothing reads them.

Revision ID: 0063_flags_to_caps
Revises: 0062_capabilities
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0063_flags_to_caps"
down_revision: Union[str, None] = "0062_capabilities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# capability key -> legacy column
_FLAGS = {
    "accounting": "accounting_access",
    "budget_management": "budget_management_access",
    "technical_office": "technical_office_access",
    "daily_payments": "daily_payments_access",
    "workspace": "workspace_access",
    "user_management": "user_management_access",
}


def upgrade() -> None:
    for key, column in _FLAGS.items():
        op.execute(
            f"""
            INSERT INTO user_capabilities (id, user_id, capability, granted_by, granted_at)
            SELECT gen_random_uuid(), id, '{key}', {column}_granted_by, COALESCE({column}_granted_at, now())
            FROM users WHERE {column} IS TRUE
            ON CONFLICT (user_id, capability) DO NOTHING
            """
        )


def downgrade() -> None:
    keys = ", ".join(f"'{key}'" for key in _FLAGS)
    op.execute(f"DELETE FROM user_capabilities WHERE capability IN ({keys})")
