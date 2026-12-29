"""Allow statements without a section (imports whose file has no «بخش»)."""

from alembic import op
import sqlalchemy as sa

revision = "0071_statement_section_nullable"
down_revision = "0070_generated_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("to_statements", "section", existing_type=sa.String(50), nullable=True, server_default=None)


def downgrade() -> None:
    op.execute("UPDATE to_statements SET section = 'اجرا' WHERE section IS NULL")
    op.alter_column("to_statements", "section", existing_type=sa.String(50), nullable=False, server_default="اجرا")
