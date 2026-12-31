"""Commerce (بازرگانی): every receipt into stock is a lot — bought (`source=purchase`) or made in the company's own
plant (`source=production`, whose unit cost may not be known yet). A sale draws from lots chosen by the user.

Stock is never stored: remaining = lot quantity − allocations of non-voided sales. Purchases and sales are
voided, not deleted, so there is a record of who removed what. Unit prices are rial *before* VAT; dates are
zero-padded shamsi `YYYY/MM/DD` strings, so they compare and sort as text.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


PRODUCTION_LABEL = "تولید خودمان"


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _user_fk() -> Mapped[uuid.UUID | None]:
    return mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _ref(target: str, ondelete: str = "RESTRICT") -> Mapped[uuid.UUID]:
    return mapped_column(PG_UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=False, index=True)


class ComProduct(Base):
    __tablename__ = "com_products"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    # Normalised name: stray spaces and Arabic letter variants must not create a second product.
    name_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="کیلو", server_default="کیلو")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ComParty(Base):
    """A counterparty; the same firm can be a supplier and a buyer."""

    __tablename__ = "com_parties"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    name_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class _Trade:
    """Columns common to a purchase and a sale."""

    id: Mapped[uuid.UUID] = _pk()
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    # Accounting voucher number; finance issues it later, so it starts empty.
    doc_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ComPurchase(_Trade, Base):
    __tablename__ = "com_purchases"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_com_purchase_quantity"),
        CheckConstraint(
            "(source = 'purchase' AND supplier_id IS NOT NULL AND unit_price IS NOT NULL)"
            " OR (source = 'production' AND supplier_id IS NULL)",
            name="ck_com_purchase_source",
        ),
    )

    product_id: Mapped[uuid.UUID] = _ref("com_products.id")
    source: Mapped[str] = mapped_column(String(12), nullable=False, default="purchase", server_default="purchase")
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("com_parties.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # NULL only for a production lot whose cost is not known yet: profit on it stays unknown, never "all profit".
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    voided_by: Mapped[uuid.UUID | None] = _user_fk()

    product: Mapped[ComProduct] = relationship(lazy="joined")
    supplier: Mapped[ComParty | None] = relationship(lazy="joined")

    @property
    def source_name(self) -> str:
        return self.supplier.name if self.supplier else PRODUCTION_LABEL


class ComSale(_Trade, Base):
    __tablename__ = "com_sales"

    product_id: Mapped[uuid.UUID] = _ref("com_products.id")
    buyer_id: Mapped[uuid.UUID] = _ref("com_parties.id")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    voided_by: Mapped[uuid.UUID | None] = _user_fk()

    product: Mapped[ComProduct] = relationship(lazy="joined")
    buyer: Mapped[ComParty] = relationship(lazy="joined")
    allocations: Mapped[list["ComSaleAllocation"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class ComSaleAllocation(Base):
    """How much of a sale came out of one purchase lot."""

    __tablename__ = "com_sale_allocations"
    __table_args__ = (
        UniqueConstraint("sale_id", "purchase_id", name="uq_com_allocation"),
        CheckConstraint("quantity > 0", name="ck_com_allocation_quantity"),
    )

    id: Mapped[uuid.UUID] = _pk()
    sale_id: Mapped[uuid.UUID] = _ref("com_sales.id", "CASCADE")
    purchase_id: Mapped[uuid.UUID] = _ref("com_purchases.id")
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)

    purchase: Mapped[ComPurchase] = relationship(lazy="joined")
