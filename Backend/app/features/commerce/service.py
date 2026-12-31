"""Commerce rules and queries.

Every change that moves stock first locks the product row (`_lock_product`), so two people selling the same
lot at once are serialised and cannot oversell it.
"""

import uuid
from collections.abc import Iterable
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.jalali import parse_jalali_date, to_jalali
from app.core.text_normalization import norm_key

from .models import ComParty, ComProduct, ComPurchase, ComSale, ComSaleAllocation
from .schemas import (
    AllocationRead,
    Ledger,
    LedgerEntry,
    LotRead,
    PartyInput,
    PartyRead,
    ProductInput,
    ProductRead,
    PurchaseInput,
    PurchasePage,
    PurchaseRead,
    PurchaseSummary,
    SaleInput,
    SalePage,
    SaleRead,
    SaleSummary,
    StockOverview,
    StockRow,
)

ZERO = Decimal("0")


def rial(value: Decimal) -> Decimal:
    """Whole rials, halves away from zero (same as SQL `round`)."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def vat_of(amount: Decimal, rate: Decimal) -> Decimal:
    return rial(amount * rate / 100)


def normalize_date(value: str | None, field: str = "date") -> str:
    """Accepts Persian digits and 1-digit parts; returns zero-padded `YYYY/MM/DD`."""
    gregorian = parse_jalali_date(norm_key(value or "").replace(" ", "/"))
    if gregorian is None:
        raise BadRequestError(f"invalid {field}: expected a shamsi YYYY/MM/DD date")
    year, month, day = to_jalali(gregorian)
    return f"{year:04d}/{month:02d}/{day:02d}"


# ------------------------------------------------------------------ basics
_Named = type[ComProduct] | type[ComParty]


def _used_clause(model: _Named):
    if model is ComProduct:
        return select(ComPurchase.id).where(ComPurchase.product_id == ComProduct.id).exists()
    return or_(
        select(ComPurchase.id).where(ComPurchase.supplier_id == ComParty.id).exists(),
        select(ComSale.id).where(ComSale.buyer_id == ComParty.id).exists(),
    )


async def _list_named(db: AsyncSession, model: _Named, q: str | None):
    stmt = select(model, _used_clause(model).label("used")).order_by(model.name_key)
    if q and norm_key(q):
        stmt = stmt.where(model.name_key.contains(norm_key(q), autoescape=True))
    return (await db.execute(stmt)).all()


async def list_products(db: AsyncSession, q: str | None = None) -> list[ProductRead]:
    return [ProductRead(id=p.id, name=p.name, unit=p.unit, used=used) for p, used in await _list_named(db, ComProduct, q)]


async def list_parties(db: AsyncSession, q: str | None = None) -> list[PartyRead]:
    return [PartyRead(id=p.id, name=p.name, used=used) for p, used in await _list_named(db, ComParty, q)]


async def _save_named(db: AsyncSession, model: _Named, item_id: uuid.UUID | None, data: ProductInput | PartyInput):
    key = norm_key(data.name)
    if not key:
        raise BadRequestError("name is required")
    if item_id is None:
        item = model()
    elif (item := await db.get(model, item_id)) is None:
        raise NotFoundError("Not found")
    clash = await db.scalar(select(model.id).where(model.name_key == key, model.id != item_id if item_id else True))
    if clash:
        raise ConflictError("این نام قبلاً ثبت شده است")
    item.name, item.name_key = " ".join(data.name.split()), key
    if isinstance(data, ProductInput):
        item.unit = data.unit
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def save_product(db: AsyncSession, data: ProductInput, product_id: uuid.UUID | None = None) -> ProductRead:
    item = await _save_named(db, ComProduct, product_id, data)
    return ProductRead(id=item.id, name=item.name, unit=item.unit)


async def save_party(db: AsyncSession, data: PartyInput, party_id: uuid.UUID | None = None) -> PartyRead:
    item = await _save_named(db, ComParty, party_id, data)
    return PartyRead(id=item.id, name=item.name)


async def delete_named(db: AsyncSession, model: _Named, item_id: uuid.UUID) -> None:
    """Only never-used entries (typos) can be removed; voided records still count as use."""
    item = await db.get(model, item_id)
    if item is None:
        raise NotFoundError("Not found")
    if await db.scalar(select(_used_clause(model)).select_from(model).where(model.id == item_id)):
        raise ConflictError("در خرید یا فروش استفاده شده و حذف نمی‌شود")
    await db.delete(item)
    await db.commit()


# ------------------------------------------------------------ stock basics
async def _lock_product(db: AsyncSession, product_id: uuid.UUID) -> None:
    if await db.scalar(select(ComProduct.id).where(ComProduct.id == product_id).with_for_update()) is None:
        raise NotFoundError("کالا پیدا نشد")


async def _require_party(db: AsyncSession, party_id: uuid.UUID | None) -> None:
    if party_id is not None and await db.get(ComParty, party_id) is None:
        raise NotFoundError("طرف‌حساب پیدا نشد")


def _sold_by_purchase(exclude_sale: uuid.UUID | None = None):
    stmt = (
        select(ComSaleAllocation.purchase_id, func.sum(ComSaleAllocation.quantity).label("sold"))
        .join(ComSale, ComSale.id == ComSaleAllocation.sale_id)
        .where(ComSale.voided_at.is_(None))
        .group_by(ComSaleAllocation.purchase_id)
    )
    if exclude_sale:
        stmt = stmt.where(ComSale.id != exclude_sale)
    return stmt.subquery()


async def _sold_quantities(db: AsyncSession, ids: Iterable[uuid.UUID], exclude_sale: uuid.UUID | None = None) -> dict:
    sold = _sold_by_purchase(exclude_sale)
    rows = await db.execute(select(sold.c.purchase_id, sold.c.sold).where(sold.c.purchase_id.in_(list(ids))))
    return dict(rows.all())


async def _active(db: AsyncSession, model, item_id: uuid.UUID):
    item = await db.scalar(
        select(model).where(model.id == item_id, model.voided_at.is_(None)).execution_options(populate_existing=True)
    )
    if item is None:
        raise NotFoundError("رکورد پیدا نشد")
    return item


# --------------------------------------------------------------- purchases
def purchase_read(p: ComPurchase, sold: Decimal) -> PurchaseRead:
    amount = None if p.unit_price is None else rial(p.quantity * p.unit_price)
    vat = None if amount is None else vat_of(amount, p.vat_rate)
    return PurchaseRead(
        id=p.id, product_id=p.product_id, product_name=p.product.name, unit=p.product.unit,
        source=p.source, supplier_id=p.supplier_id, supplier_name=p.source_name, date=p.date, quantity=p.quantity,
        sold_quantity=sold, remaining_quantity=p.quantity - sold, unit_price=p.unit_price, vat_rate=p.vat_rate,
        amount=amount, vat_amount=vat, total=None if amount is None else amount + vat, doc_no=p.doc_no, note=p.note,
    )


async def get_purchase(db: AsyncSession, purchase_id: uuid.UUID) -> PurchaseRead:
    purchase = await _active(db, ComPurchase, purchase_id)
    return purchase_read(purchase, (await _sold_quantities(db, [purchase.id])).get(purchase.id, ZERO))


async def create_purchase(db: AsyncSession, data: PurchaseInput, user_id: uuid.UUID) -> PurchaseRead:
    await _lock_product(db, data.product_id)
    await _require_party(db, data.supplier_id)
    values = data.model_dump()
    values.update(date=normalize_date(data.date), doc_no=data.doc_no or None, note=data.note or None)
    purchase = ComPurchase(**values, created_by=user_id)
    db.add(purchase)
    await db.commit()
    return await get_purchase(db, purchase.id)


async def update_purchase(db: AsyncSession, purchase_id: uuid.UUID, data: PurchaseInput) -> PurchaseRead:
    current = await _active(db, ComPurchase, purchase_id)
    product_id = current.product_id
    if data.source != current.source:
        raise BadRequestError("خرید و تولید به هم تبدیل نمی‌شوند؛ ابطال و دوباره ثبت کنید")
    if data.product_id != product_id:
        raise BadRequestError("کالای خرید قابل تغییر نیست؛ خرید را ابطال و دوباره ثبت کنید")
    await _lock_product(db, product_id)
    purchase = await _active(db, ComPurchase, purchase_id)
    await _require_party(db, data.supplier_id)

    date = normalize_date(data.date)
    sold, first_sale = (
        await db.execute(
            select(func.coalesce(func.sum(ComSaleAllocation.quantity), 0), func.min(ComSale.date))
            .join(ComSale, ComSale.id == ComSaleAllocation.sale_id)
            .where(ComSaleAllocation.purchase_id == purchase_id, ComSale.voided_at.is_(None))
        )
    ).one()
    if data.quantity < sold:
        raise ConflictError(f"از این خرید {sold.normalize():f} فروخته شده؛ مقدار نمی‌تواند کمتر از آن باشد")
    if first_sale and date > first_sale:
        raise ConflictError(f"از این خرید در {first_sale} فروخته شده؛ تاریخ خرید نمی‌تواند بعد از آن باشد")

    purchase.supplier_id, purchase.date, purchase.quantity = data.supplier_id, date, data.quantity
    purchase.unit_price, purchase.vat_rate = data.unit_price, data.vat_rate
    purchase.doc_no, purchase.note = data.doc_no or None, data.note or None
    await db.commit()
    return await get_purchase(db, purchase_id)


async def void_purchase(db: AsyncSession, purchase_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await _lock_product(db, (await _active(db, ComPurchase, purchase_id)).product_id)
    purchase = await _active(db, ComPurchase, purchase_id)
    if (await _sold_quantities(db, [purchase_id])).get(purchase_id):
        raise ConflictError("از این خرید فروش ثبت شده؛ اول فروش‌های آن را ابطال کنید")
    purchase.voided_at, purchase.voided_by = datetime.now(timezone.utc), user_id
    await db.commit()


class PurchaseFilters:
    def __init__(
        self,
        q: str | None = None,
        product_id: uuid.UUID | None = None,
        supplier_id: uuid.UUID | None = None,
        source: str | None = None,
        missing_cost: bool = False,
        date_from: str | None = None,
        date_to: str | None = None,
        missing_doc: bool = False,
        in_stock: bool = False,
        order_by: str | None = None,
        order: str | None = None,
    ):
        self.q, self.product_id, self.supplier_id = q, product_id, supplier_id
        self.source, self.missing_cost = source, missing_cost
        self.date_from, self.date_to = date_from, date_to
        self.missing_doc, self.in_stock = missing_doc, in_stock
        self.order_by, self.order = order_by, order


class SaleFilters:
    def __init__(
        self,
        q: str | None = None,
        product_id: uuid.UUID | None = None,
        buyer_id: uuid.UUID | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        missing_doc: bool = False,
        order_by: str | None = None,
        order: str | None = None,
    ):
        self.q, self.product_id, self.buyer_id = q, product_id, buyer_id
        self.date_from, self.date_to, self.missing_doc = date_from, date_to, missing_doc
        self.order_by, self.order = order_by, order


def _common_where(stmt: Select, model, party_id_column, f: PurchaseFilters | SaleFilters) -> Select:
    stmt = stmt.where(model.voided_at.is_(None))
    if f.product_id:
        stmt = stmt.where(model.product_id == f.product_id)
    if f.date_from:
        stmt = stmt.where(model.date >= normalize_date(f.date_from, "date_from"))
    if f.date_to:
        stmt = stmt.where(model.date <= normalize_date(f.date_to, "date_to"))
    if f.missing_doc:
        stmt = stmt.where(model.doc_no.is_(None))
    if f.q and (needle := norm_key(f.q)):
        stmt = stmt.where(
            or_(
                ComProduct.name_key.contains(needle, autoescape=True),
                func.coalesce(ComParty.name_key, "").contains(needle, autoescape=True),
                model.doc_no.icontains(f.q.strip(), autoescape=True),
                model.note.icontains(f.q.strip(), autoescape=True),
            )
        )
    return stmt


def _ordered(stmt: Select, keys: dict, f: PurchaseFilters | SaleFilters, model) -> Select:
    """`order_by=a,b&order=asc,desc`; keys are whitelisted. Newest first by default."""
    names = [n for n in (f.order_by or "date").split(",") if n]
    directions = (f.order or "desc").split(",")
    for index, name in enumerate(names):
        if name not in keys:
            raise BadRequestError(f"invalid order_by: {name}")
        direction = directions[index] if index < len(directions) else "asc"
        column = keys[name]
        stmt = stmt.order_by((column.desc() if direction == "desc" else column.asc()).nulls_last())
    return stmt.order_by(model.created_at.desc(), model.id)


async def list_purchases(db: AsyncSession, f: PurchaseFilters, limit: int | None = None, offset: int = 0) -> PurchasePage:
    sold = _sold_by_purchase()
    sold_qty = func.coalesce(sold.c.sold, 0)
    amount = func.round(ComPurchase.quantity * ComPurchase.unit_price)
    vat = func.round(amount * ComPurchase.vat_rate / 100)

    def build(*columns) -> Select:
        stmt = (
            select(*columns)
            .select_from(ComPurchase)
            .join(ComProduct, ComProduct.id == ComPurchase.product_id)
            .outerjoin(ComParty, ComParty.id == ComPurchase.supplier_id)
            .outerjoin(sold, sold.c.purchase_id == ComPurchase.id)
        )
        stmt = _common_where(stmt, ComPurchase, ComPurchase.supplier_id, f)
        if f.supplier_id:
            stmt = stmt.where(ComPurchase.supplier_id == f.supplier_id)
        if f.source:
            stmt = stmt.where(ComPurchase.source == f.source)
        if f.missing_cost:
            stmt = stmt.where(ComPurchase.unit_price.is_(None))
        if f.in_stock:
            stmt = stmt.where(ComPurchase.quantity > sold_qty)
        return stmt

    keys = {
        "date": ComPurchase.date, "product": ComProduct.name_key, "supplier": ComParty.name_key,
        "quantity": ComPurchase.quantity, "remaining": ComPurchase.quantity - sold_qty,
        "unit_price": ComPurchase.unit_price, "total": amount + vat, "doc_no": ComPurchase.doc_no,
    }
    totals = (
        await db.execute(
            build(
                func.count(),
                func.coalesce(func.sum(amount), 0),
                func.coalesce(func.sum(vat), 0),
                func.count().filter(ComPurchase.doc_no.is_(None)),
                func.count().filter(ComPurchase.unit_price.is_(None)),
            )
        )
    ).one()
    stmt = _ordered(build(ComPurchase, sold_qty), keys, f, ComPurchase).offset(offset).limit(limit)
    rows = (await db.execute(stmt)).unique().all()
    count, total_amount, total_vat, missing, missing_cost = totals
    return PurchasePage(
        items=[purchase_read(p, Decimal(s)) for p, s in rows],
        total=count,
        summary=PurchaseSummary(
            amount=total_amount, vat_amount=total_vat, total=total_amount + total_vat, missing_doc=missing,
            missing_cost=missing_cost,
        ),
    )


# ------------------------------------------------------------------- sales
def sale_read(s: ComSale) -> SaleRead:
    quantity = sum((a.quantity for a in s.allocations), ZERO)
    amount = rial(quantity * s.unit_price)
    vat = vat_of(amount, s.vat_rate)
    cost = None
    if all(a.purchase.unit_price is not None for a in s.allocations):
        cost = sum((rial(a.quantity * a.purchase.unit_price) for a in s.allocations), ZERO)
    allocations = sorted(s.allocations, key=lambda a: (a.purchase.date, a.purchase.created_at))
    return SaleRead(
        id=s.id, product_id=s.product_id, product_name=s.product.name, unit=s.product.unit, buyer_id=s.buyer_id,
        buyer_name=s.buyer.name, date=s.date, quantity=quantity, unit_price=s.unit_price, vat_rate=s.vat_rate,
        amount=amount, vat_amount=vat, total=amount + vat, cost=cost, profit=None if cost is None else amount - cost, doc_no=s.doc_no,
        note=s.note,
        allocations=[
            AllocationRead(
                purchase_id=a.purchase_id, purchase_date=a.purchase.date, supplier_name=a.purchase.source_name,
                unit_cost=a.purchase.unit_price, quantity=a.quantity,
            )
            for a in allocations
        ],
    )


async def get_sale(db: AsyncSession, sale_id: uuid.UUID) -> SaleRead:
    return sale_read(await _active(db, ComSale, sale_id))


async def _check_allocations(db: AsyncSession, data: SaleInput, date: str, sale_id: uuid.UUID | None) -> None:
    """Caller holds the product lock. `sale_id` is the sale being edited: its own quantities are free again."""
    ids = [a.purchase_id for a in data.allocations]
    if len(set(ids)) != len(ids):
        raise BadRequestError("هر خرید فقط یک بار در فروش می‌آید")
    lots = {
        p.id: p
        for p in (
            await db.scalars(
                select(ComPurchase)
                .where(ComPurchase.id.in_(ids), ComPurchase.voided_at.is_(None), ComPurchase.product_id == data.product_id)
                .execution_options(populate_existing=True)
            )
        ).unique()
    }
    sold = await _sold_quantities(db, ids, exclude_sale=sale_id)
    for allocation in data.allocations:
        lot = lots.get(allocation.purchase_id)
        if lot is None:
            raise BadRequestError("خرید انتخاب‌شده برای این کالا پیدا نشد")
        if lot.date > date:
            raise ConflictError(f"تاریخ فروش نمی‌تواند قبل از تاریخ خرید ({lot.date}) باشد")
        remaining = lot.quantity - sold.get(lot.id, ZERO)
        if allocation.quantity > remaining:
            raise ConflictError(f"مانده‌ی خرید {lot.date} فقط {remaining.normalize():f} است")


async def save_sale(db: AsyncSession, data: SaleInput, user_id: uuid.UUID, sale_id: uuid.UUID | None = None) -> SaleRead:
    if sale_id and (await _active(db, ComSale, sale_id)).product_id != data.product_id:
        raise BadRequestError("کالای فروش قابل تغییر نیست؛ فروش را ابطال و دوباره ثبت کنید")
    await _lock_product(db, data.product_id)
    await _require_party(db, data.buyer_id)
    date = normalize_date(data.date)
    await _check_allocations(db, data, date, sale_id)

    if sale_id:
        sale = await _active(db, ComSale, sale_id)
    else:
        sale = ComSale(product_id=data.product_id, created_by=user_id, allocations=[])
        db.add(sale)
    sale.buyer_id, sale.date, sale.unit_price, sale.vat_rate = data.buyer_id, date, data.unit_price, data.vat_rate
    sale.doc_no, sale.note = data.doc_no or None, data.note or None

    # Update rows in place: deleting and re-inserting the same (sale, purchase) pair in one flush would
    # trip the unique constraint.
    current = {a.purchase_id: a for a in sale.allocations}
    wanted = []
    for item in data.allocations:
        row = current.get(item.purchase_id) or ComSaleAllocation(purchase_id=item.purchase_id)
        row.quantity = item.quantity
        wanted.append(row)
    sale.allocations = wanted
    await db.commit()
    return await get_sale(db, sale.id)


async def void_sale(db: AsyncSession, sale_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await _lock_product(db, (await _active(db, ComSale, sale_id)).product_id)
    sale = await _active(db, ComSale, sale_id)
    sale.voided_at, sale.voided_by = datetime.now(timezone.utc), user_id
    await db.commit()


def _sale_totals():
    """Per-sale quantity and cost, computed exactly like `sale_read` does."""
    return (
        select(
            ComSaleAllocation.sale_id,
            func.sum(ComSaleAllocation.quantity).label("quantity"),
            # NULL as soon as one lot has no cost (a plain SUM would silently skip it).
            case(
                (func.count() == func.count(ComPurchase.unit_price),
                 func.sum(func.round(ComSaleAllocation.quantity * ComPurchase.unit_price))),
            ).label("cost"),
        )
        .join(ComPurchase, ComPurchase.id == ComSaleAllocation.purchase_id)
        .group_by(ComSaleAllocation.sale_id)
        .subquery()
    )


async def list_sales(db: AsyncSession, f: SaleFilters, limit: int | None = None, offset: int = 0) -> SalePage:
    per_sale = _sale_totals()
    amount = func.round(per_sale.c.quantity * ComSale.unit_price)
    vat = func.round(amount * ComSale.vat_rate / 100)

    def build(*columns) -> Select:
        stmt = (
            select(*columns)
            .select_from(ComSale)
            .join(ComProduct, ComProduct.id == ComSale.product_id)
            .join(ComParty, ComParty.id == ComSale.buyer_id)
            .join(per_sale, per_sale.c.sale_id == ComSale.id)
        )
        stmt = _common_where(stmt, ComSale, ComSale.buyer_id, f)
        if f.buyer_id:
            stmt = stmt.where(ComSale.buyer_id == f.buyer_id)
        return stmt

    keys = {
        "date": ComSale.date, "product": ComProduct.name_key, "buyer": ComParty.name_key,
        "quantity": per_sale.c.quantity, "unit_price": ComSale.unit_price, "total": amount + vat,
        "profit": amount - per_sale.c.cost, "doc_no": ComSale.doc_no,
    }
    count, total_amount, total_vat, profit, missing, unknown_cost = (
        await db.execute(
            build(
                func.count(),
                func.coalesce(func.sum(amount), 0),
                func.coalesce(func.sum(vat), 0),
                func.coalesce(func.sum(amount - per_sale.c.cost), 0),
                func.count().filter(ComSale.doc_no.is_(None)),
                func.count().filter(per_sale.c.cost.is_(None)),
            )
        )
    ).one()
    stmt = _ordered(build(ComSale), keys, f, ComSale).offset(offset).limit(limit)
    sales = (await db.scalars(stmt)).unique().all()
    return SalePage(
        items=[sale_read(s) for s in sales],
        total=count,
        summary=SaleSummary(
            amount=total_amount, vat_amount=total_vat, total=total_amount + total_vat, profit=profit, missing_doc=missing,
            unknown_cost=unknown_cost,
        ),
    )


# ------------------------------------------------------------------- stock
def _lot(p: ComPurchase, remaining: Decimal) -> LotRead:
    return LotRead(
        purchase_id=p.id, source=p.source, date=p.date, supplier_name=p.source_name, unit_price=p.unit_price,
        quantity=p.quantity, remaining_quantity=remaining,
    )


async def _purchases_with_sold(db: AsyncSession, product_id: uuid.UUID | None = None, exclude_sale: uuid.UUID | None = None):
    sold = _sold_by_purchase(exclude_sale)
    stmt = (
        select(ComPurchase, func.coalesce(sold.c.sold, 0))
        .outerjoin(sold, sold.c.purchase_id == ComPurchase.id)
        .where(ComPurchase.voided_at.is_(None))
        .order_by(ComPurchase.date, ComPurchase.created_at, ComPurchase.id)
    )
    if product_id:
        stmt = stmt.where(ComPurchase.product_id == product_id)
    return [(p, Decimal(s)) for p, s in (await db.execute(stmt)).unique().all()]


async def open_lots(db: AsyncSession, product_id: uuid.UUID, sale_id: uuid.UUID | None = None) -> list[LotRead]:
    """Oldest first. With `sale_id`, the quantities that sale holds are counted as available."""
    rows = await _purchases_with_sold(db, product_id, sale_id)
    return [_lot(p, p.quantity - sold) for p, sold in rows if p.quantity > sold]


async def stock_overview(db: AsyncSession, date_from: str | None = None, date_to: str | None = None) -> StockOverview:
    """Stock is always as of now; `date_from`/`date_to` only scope the purchase, sale and profit figures."""
    rows: dict[uuid.UUID, StockRow] = {}
    for purchase, sold in await _purchases_with_sold(db):
        row = rows.get(purchase.product_id)
        if row is None:
            row = rows[purchase.product_id] = StockRow(
                product_id=purchase.product_id, product_name=purchase.product.name, unit=purchase.product.unit,
                purchased_quantity=ZERO, sold_quantity=ZERO, remaining_quantity=ZERO, stock_value=ZERO, unpriced_quantity=ZERO, lots=[],
            )
        remaining = purchase.quantity - sold
        row.purchased_quantity += purchase.quantity
        row.sold_quantity += sold
        row.remaining_quantity += remaining
        if remaining > 0:
            if purchase.unit_price is None:
                row.unpriced_quantity += remaining
            else:
                row.stock_value += rial(remaining * purchase.unit_price)
            row.lots.append(_lot(purchase, remaining))

    period = {"date_from": date_from, "date_to": date_to}
    bought = (await list_purchases(db, PurchaseFilters(source="purchase", **period), limit=0)).summary
    sold_summary = (await list_sales(db, SaleFilters(**period), limit=0)).summary
    missing_purchases = (await list_purchases(db, PurchaseFilters(source="purchase", missing_doc=True), limit=0)).total
    missing_sales = (await list_sales(db, SaleFilters(missing_doc=True), limit=0)).total
    items = sorted(rows.values(), key=lambda r: (r.remaining_quantity <= 0, norm_key(r.product_name)))
    return StockOverview(
        items=items,
        stock_value=sum((r.stock_value for r in items), ZERO),
        purchase_amount=bought.amount,
        sale_amount=sold_summary.amount,
        profit=sold_summary.profit,
        purchases_missing_doc=missing_purchases,
        sales_missing_doc=missing_sales,
        sales_unknown_cost=sold_summary.unknown_cost,
    )


async def product_ledger(db: AsyncSession, product_id: uuid.UUID) -> Ledger:
    """Kardex: every receipt and issue in date order with the running balance (receipts first within a day)."""
    product = await db.get(ComProduct, product_id)
    if product is None:
        raise NotFoundError("کالا پیدا نشد")
    events = [
        (p.date, 0, p.created_at, p.source, p.id, p.source_name, p.quantity, ZERO, p.unit_price, p.doc_no)
        for p, _ in await _purchases_with_sold(db, product_id)
    ]
    sales = (
        await db.scalars(select(ComSale).where(ComSale.product_id == product_id, ComSale.voided_at.is_(None)))
    ).unique()
    events += [
        (s.date, 1, s.created_at, "sale", s.id, s.buyer.name, ZERO,
         sum((a.quantity for a in s.allocations), ZERO), s.unit_price, s.doc_no)
        for s in sales
    ]
    balance, entries = ZERO, []
    for date, _, _, kind, item_id, party, qty_in, qty_out, price, doc_no in sorted(events, key=lambda e: e[:3]):
        balance += qty_in - qty_out
        entries.append(
            LedgerEntry(
                kind=kind, id=item_id, date=date, party_name=party, quantity_in=qty_in, quantity_out=qty_out,
                balance=balance, unit_price=price, doc_no=doc_no,
            )
        )
    return Ledger(product=ProductRead(id=product.id, name=product.name, unit=product.unit), entries=entries)


async def set_doc_number(db: AsyncSession, kind: str, ids: list[uuid.UUID], doc_no: str) -> int:
    """One voucher number on several rows; an empty string clears it."""
    model = ComPurchase if kind == "purchase" else ComSale
    rows = (await db.scalars(select(model).where(model.id.in_(ids), model.voided_at.is_(None)))).unique().all()
    if len(rows) != len(set(ids)):
        raise NotFoundError("بعضی ردیف‌ها پیدا نشدند")
    for row in rows:
        row.doc_no = doc_no or None
    await db.commit()
    return len(rows)
