"""Commerce HTTP API. Registered only when `COMMERCE_ENABLED=true`; reads need `commerce.read`, changes
`commerce.write`."""

import asyncio
import uuid
from functools import partial
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_commerce_read, require_commerce_write
from app.features.auth.models import User

from . import export, service
from .models import ComParty, ComProduct
from .schemas import (
    DocNumberInput,
    Ledger,
    LotRead,
    PartyInput,
    PartyRead,
    ProductInput,
    ProductRead,
    PurchaseInput,
    PurchasePage,
    PurchaseRead,
    SaleInput,
    SalePage,
    SaleRead,
    StockOverview,
)
from .service import PurchaseFilters, SaleFilters

router = APIRouter(prefix="/commerce", tags=["commerce"])
_READ = [Depends(require_commerce_read)]
_WRITE = [Depends(require_commerce_write)]


# ------------------------------------------------------------------ basics
@router.get("/products", response_model=list[ProductRead], dependencies=_READ)
async def list_products(q: str | None = None, db: AsyncSession = Depends(get_db)):
    return await service.list_products(db, q)


@router.post("/products", response_model=ProductRead, status_code=201, dependencies=_WRITE)
async def create_product(data: ProductInput, db: AsyncSession = Depends(get_db)):
    return await service.save_product(db, data)


@router.put("/products/{product_id}", response_model=ProductRead, dependencies=_WRITE)
async def update_product(product_id: uuid.UUID, data: ProductInput, db: AsyncSession = Depends(get_db)):
    return await service.save_product(db, data, product_id)


@router.delete("/products/{product_id}", status_code=204, dependencies=_WRITE)
async def delete_product(product_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_named(db, ComProduct, product_id)


@router.get("/products/{product_id}/ledger", response_model=Ledger, dependencies=_READ)
async def product_ledger(product_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.product_ledger(db, product_id)


@router.get("/parties", response_model=list[PartyRead], dependencies=_READ)
async def list_parties(q: str | None = None, db: AsyncSession = Depends(get_db)):
    return await service.list_parties(db, q)


@router.post("/parties", response_model=PartyRead, status_code=201, dependencies=_WRITE)
async def create_party(data: PartyInput, db: AsyncSession = Depends(get_db)):
    return await service.save_party(db, data)


@router.put("/parties/{party_id}", response_model=PartyRead, dependencies=_WRITE)
async def update_party(party_id: uuid.UUID, data: PartyInput, db: AsyncSession = Depends(get_db)):
    return await service.save_party(db, data, party_id)


@router.delete("/parties/{party_id}", status_code=204, dependencies=_WRITE)
async def delete_party(party_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await service.delete_named(db, ComParty, party_id)


# --------------------------------------------------------------- purchases
@router.get("/purchases", response_model=PurchasePage, dependencies=_READ)
async def list_purchases(
    filters: PurchaseFilters = Depends(),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_purchases(db, filters, limit, offset)


@router.get("/purchases/{purchase_id}", response_model=PurchaseRead, dependencies=_READ)
async def get_purchase(purchase_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.get_purchase(db, purchase_id)


@router.post("/purchases", response_model=PurchaseRead, status_code=201)
async def create_purchase(data: PurchaseInput, user: User = Depends(require_commerce_write), db: AsyncSession = Depends(get_db)):
    return await service.create_purchase(db, data, user.id)


@router.put("/purchases/{purchase_id}", response_model=PurchaseRead, dependencies=_WRITE)
async def update_purchase(purchase_id: uuid.UUID, data: PurchaseInput, db: AsyncSession = Depends(get_db)):
    return await service.update_purchase(db, purchase_id, data)


@router.delete("/purchases/{purchase_id}", status_code=204)
async def void_purchase(purchase_id: uuid.UUID, user: User = Depends(require_commerce_write), db: AsyncSession = Depends(get_db)):
    await service.void_purchase(db, purchase_id, user.id)


# ------------------------------------------------------------------- sales
@router.get("/sales", response_model=SalePage, dependencies=_READ)
async def list_sales(
    filters: SaleFilters = Depends(),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_sales(db, filters, limit, offset)


@router.get("/sales/{sale_id}", response_model=SaleRead, dependencies=_READ)
async def get_sale(sale_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    return await service.get_sale(db, sale_id)


@router.post("/sales", response_model=SaleRead, status_code=201)
async def create_sale(data: SaleInput, user: User = Depends(require_commerce_write), db: AsyncSession = Depends(get_db)):
    return await service.save_sale(db, data, user.id)


@router.put("/sales/{sale_id}", response_model=SaleRead)
async def update_sale(sale_id: uuid.UUID, data: SaleInput, user: User = Depends(require_commerce_write), db: AsyncSession = Depends(get_db)):
    return await service.save_sale(db, data, user.id, sale_id)


@router.delete("/sales/{sale_id}", status_code=204)
async def void_sale(sale_id: uuid.UUID, user: User = Depends(require_commerce_write), db: AsyncSession = Depends(get_db)):
    await service.void_sale(db, sale_id, user.id)


# ------------------------------------------------------------------- stock
@router.get("/stock", response_model=StockOverview, dependencies=_READ)
async def stock(date_from: str | None = None, date_to: str | None = None, db: AsyncSession = Depends(get_db)):
    return await service.stock_overview(db, date_from, date_to)


@router.get("/lots", response_model=list[LotRead], dependencies=_READ)
async def lots(product_id: uuid.UUID, sale_id: uuid.UUID | None = None, db: AsyncSession = Depends(get_db)):
    return await service.open_lots(db, product_id, sale_id)


@router.post("/doc-number", dependencies=_WRITE)
async def doc_number(data: DocNumberInput, db: AsyncSession = Depends(get_db)):
    return {"updated": await service.set_doc_number(db, data.kind, data.ids, data.doc_no)}


# ----------------------------------------------------------------- exports
@router.get("/export/{kind}", dependencies=_READ)
async def export_xlsx(
    kind: Literal["purchases", "sales", "stock", "workbook"],
    purchase_filters: PurchaseFilters = Depends(),
    sale_filters: SaleFilters = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """`purchases`/`sales` take the same filters as their lists; `workbook` is everything, unfiltered."""
    if kind == "purchases":
        production = purchase_filters.source == "production"
        purchase_filters.source = purchase_filters.source or "purchase"
        items = (await service.list_purchases(db, purchase_filters)).items
        builders = [partial(export.production_sheet, lots=items) if production else partial(export.purchases_sheet, purchases=items)]
        name = "تولید" if production else "خریدها"
    elif kind == "sales":
        page = await service.list_sales(db, sale_filters)
        builders = [partial(export.sales_sheet, sales=page.items)]
        name = "فروش‌ها"
    elif kind == "stock":
        builders = [partial(export.stock_sheet, stock=(await service.stock_overview(db)).items)]
        name = "موجودی انبار"
    else:
        purchases = (await service.list_purchases(db, PurchaseFilters())).items
        sales = (await service.list_sales(db, SaleFilters())).items
        builders = [
            partial(export.book_sheet, purchases=purchases, sales=sales),
            partial(export.purchases_sheet, purchases=[p for p in purchases if p.source == "purchase"]),
            partial(export.production_sheet, lots=[p for p in purchases if p.source == "production"]),
            partial(export.sales_sheet, sales=sales),
            partial(export.stock_sheet, stock=(await service.stock_overview(db)).items),
        ]
        name = "بازرگانی"
    payload = await asyncio.to_thread(export.workbook_bytes, *builders)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name + '.xlsx')}"},
    )
