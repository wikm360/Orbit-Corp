"""backfill granular technical-office permissions for existing users

Revision ID: 0073_to_permissions
Revises: 0072_khorame_relink
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0073_to_permissions"
down_revision: Union[str, None] = "0072_khorame_relink"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_GRANULAR_KEYS = (
    "technical_office.contracts.read",
    "technical_office.contracts.write",
    "technical_office.statements.read",
    "technical_office.statements.write",
    "technical_office.incomes.read",
    "technical_office.incomes.write",
)


def upgrade() -> None:
    # The former technical_office switch meant full read/write access. Preserve that
    # exact effective access while moving existing users to the six granular switches.
    for key in _GRANULAR_KEYS:
        op.execute(
            f"""
            INSERT INTO user_capabilities (id, user_id, capability, granted_by, granted_at)
            SELECT gen_random_uuid(), u.id, '{key}',
                   COALESCE(old.granted_by, u.technical_office_access_granted_by),
                   COALESCE(old.granted_at, u.technical_office_access_granted_at, now())
            FROM users AS u
            LEFT JOIN user_capabilities AS old
              ON old.user_id = u.id AND old.capability = 'technical_office'
             AND old.scope_type IS NULL AND old.scope_id IS NULL
            WHERE (u.technical_office_access IS TRUE OR old.id IS NOT NULL)
              AND NOT EXISTS (
                  SELECT 1 FROM user_capabilities AS existing
                  WHERE existing.user_id = u.id AND existing.capability = '{key}'
                    AND existing.scope_type IS NULL AND existing.scope_id IS NULL
              )
            """
        )


def downgrade() -> None:
    keys = ", ".join(f"'{key}'" for key in _GRANULAR_KEYS)
    op.execute(f"DELETE FROM user_capabilities WHERE capability IN ({keys}) AND scope_type IS NULL AND scope_id IS NULL")
