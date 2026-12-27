"""support a shared read-only library for retained project documents

Revision ID: 0067_shared_document_library
Revises: 0066_data_lab
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0067_shared_document_library"
down_revision: Union[str, None] = "0066_data_lab"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("teams", sa.Column("is_system", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("projects", sa.Column("is_shared_library", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index(
        "uq_project_shared_library",
        "projects",
        ["is_shared_library"],
        unique=True,
        postgresql_where=sa.text("is_shared_library"),
    )
    op.execute("UPDATE projects SET name = 'کتابخانه' WHERE is_shared_library IS TRUE")


def downgrade() -> None:
    op.drop_index("uq_project_shared_library", table_name="projects")
    op.drop_column("projects", "is_shared_library")
    op.drop_column("teams", "is_system")
