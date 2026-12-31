"""commerce module: products, parties, purchases, sales and their lot allocations

Revision ID: 0074_commerce
Revises: 0073_to_permissions
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0074_commerce"
down_revision: Union[str, None] = "0073_to_permissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_UUID = postgresql.UUID(as_uuid=True)


def _id() -> sa.Column:
    return sa.Column("id", _UUID, primary_key=True)


def _ref(name: str, target: str, ondelete: str = "RESTRICT") -> sa.Column:
    return sa.Column(name, _UUID, sa.ForeignKey(target, ondelete=ondelete), nullable=False)


def _user(name: str) -> sa.Column:
    return sa.Column(name, _UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _trade_columns() -> list[sa.Column]:
    return [
        sa.Column("date", sa.String(10), nullable=False),
        sa.Column("vat_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("doc_no", sa.String(60), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        _user("created_by"),
        _user("voided_by"),
    ]


def upgrade() -> None:
    op.create_table(
        "com_products",
        _id(),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("name_key", sa.String(300), nullable=False, unique=True),
        sa.Column("unit", sa.String(30), server_default="کیلو", nullable=False),
        _timestamp("created_at"),
    )
    op.create_table(
        "com_parties",
        _id(),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("name_key", sa.String(300), nullable=False, unique=True),
        _timestamp("created_at"),
    )
    op.create_table(
        "com_purchases",
        _id(),
        _ref("product_id", "com_products.id"),
        sa.Column("source", sa.String(12), server_default="purchase", nullable=False),
        sa.Column("supplier_id", _UUID, sa.ForeignKey("com_parties.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("unit_price", sa.Numeric(20, 2), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        *_trade_columns(),
        sa.CheckConstraint("quantity > 0", name="ck_com_purchase_quantity"),
        sa.CheckConstraint(
            "(source = 'purchase' AND supplier_id IS NOT NULL AND unit_price IS NOT NULL)"
            " OR (source = 'production' AND supplier_id IS NULL)",
            name="ck_com_purchase_source",
        ),
    )
    op.create_table(
        "com_sales",
        _id(),
        _ref("product_id", "com_products.id"),
        _ref("buyer_id", "com_parties.id"),
        sa.Column("unit_price", sa.Numeric(20, 2), nullable=False),
        *_trade_columns(),
    )
    op.create_table(
        "com_sale_allocations",
        _id(),
        _ref("sale_id", "com_sales.id", "CASCADE"),
        _ref("purchase_id", "com_purchases.id"),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=False),
        sa.UniqueConstraint("sale_id", "purchase_id", name="uq_com_allocation"),
        sa.CheckConstraint("quantity > 0", name="ck_com_allocation_quantity"),
    )
    for table, column in (
        ("com_purchases", "product_id"), ("com_purchases", "supplier_id"), ("com_purchases", "date"),
        ("com_sales", "product_id"), ("com_sales", "buyer_id"), ("com_sales", "date"),
        ("com_sale_allocations", "sale_id"), ("com_sale_allocations", "purchase_id"),
    ):
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table in ("com_sale_allocations", "com_sales", "com_purchases", "com_parties", "com_products"):
        op.drop_table(table)
