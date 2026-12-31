import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=3)]
Price = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
VatRate = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
DocNo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


# ------------------------------------------------------------------ basics
class ProductInput(BaseModel):
    name: Name
    unit: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)] = "کیلو"


class PartyInput(BaseModel):
    name: Name


class ProductRead(BaseModel):
    id: uuid.UUID
    name: str
    unit: str
    used: bool = False


class PartyRead(BaseModel):
    id: uuid.UUID
    name: str
    used: bool = False


# --------------------------------------------------------------- purchases
Source = Literal["purchase", "production"]


class PurchaseInput(BaseModel):
    """A stock receipt. Production has no supplier and no VAT, and its cost may be left empty."""

    source: Source = "purchase"
    product_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    date: str
    quantity: Quantity
    unit_price: Price | None = None
    vat_rate: VatRate = Decimal("10")
    doc_no: DocNo | None = None
    note: Note | None = None

    @model_validator(mode="after")
    def _by_source(self):
        if self.source == "purchase":
            if self.supplier_id is None or self.unit_price is None:
                raise ValueError("a purchase needs a supplier and a unit price")
        else:
            self.supplier_id, self.vat_rate = None, Decimal("0")
        return self


class PurchaseRead(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    unit: str
    source: Source
    supplier_id: uuid.UUID | None
    supplier_name: str
    date: str
    quantity: Decimal
    sold_quantity: Decimal
    remaining_quantity: Decimal
    unit_price: Decimal | None
    vat_rate: Decimal
    amount: Decimal | None
    vat_amount: Decimal | None
    total: Decimal | None
    doc_no: str | None
    note: str | None


class PurchaseSummary(BaseModel):
    amount: Decimal
    vat_amount: Decimal
    total: Decimal
    missing_doc: int
    missing_cost: int


class PurchasePage(BaseModel):
    items: list[PurchaseRead]
    total: int
    summary: PurchaseSummary


# ------------------------------------------------------------------- sales
class AllocationInput(BaseModel):
    purchase_id: uuid.UUID
    quantity: Quantity


class SaleInput(BaseModel):
    product_id: uuid.UUID
    buyer_id: uuid.UUID
    date: str
    unit_price: Price
    vat_rate: VatRate = Decimal("10")
    doc_no: DocNo | None = None
    note: Note | None = None
    allocations: list[AllocationInput] = Field(min_length=1, max_length=200)


class AllocationRead(BaseModel):
    purchase_id: uuid.UUID
    purchase_date: str
    supplier_name: str
    unit_cost: Decimal | None
    quantity: Decimal


class SaleRead(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    unit: str
    buyer_id: uuid.UUID
    buyer_name: str
    date: str
    quantity: Decimal
    unit_price: Decimal
    vat_rate: Decimal
    amount: Decimal
    vat_amount: Decimal
    total: Decimal
    cost: Decimal | None
    profit: Decimal | None
    doc_no: str | None
    note: str | None
    allocations: list[AllocationRead]


class SaleSummary(BaseModel):
    amount: Decimal
    vat_amount: Decimal
    total: Decimal
    profit: Decimal
    missing_doc: int
    # Sales whose cost is not fully known; their profit is not part of `profit`.
    unknown_cost: int


class SalePage(BaseModel):
    items: list[SaleRead]
    total: int
    summary: SaleSummary


# ------------------------------------------------------------------- stock
class LotRead(BaseModel):
    """A purchase or production lot that still has something to sell."""

    purchase_id: uuid.UUID
    source: Source
    date: str
    supplier_name: str
    unit_price: Decimal | None
    quantity: Decimal
    remaining_quantity: Decimal


class StockRow(BaseModel):
    product_id: uuid.UUID
    product_name: str
    unit: str
    purchased_quantity: Decimal
    sold_quantity: Decimal
    remaining_quantity: Decimal
    stock_value: Decimal
    # Remaining quantity with no known cost: not included in `stock_value`.
    unpriced_quantity: Decimal
    lots: list[LotRead]


class StockOverview(BaseModel):
    items: list[StockRow]
    stock_value: Decimal
    purchase_amount: Decimal
    sale_amount: Decimal
    profit: Decimal
    purchases_missing_doc: int
    sales_missing_doc: int
    sales_unknown_cost: int


class LedgerEntry(BaseModel):
    kind: Literal["purchase", "production", "sale"]
    id: uuid.UUID
    date: str
    party_name: str
    quantity_in: Decimal
    quantity_out: Decimal
    balance: Decimal
    unit_price: Decimal | None
    doc_no: str | None


class Ledger(BaseModel):
    product: ProductRead
    entries: list[LedgerEntry]


class DocNumberInput(BaseModel):
    kind: Literal["purchase", "sale"]
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    doc_no: DocNo
