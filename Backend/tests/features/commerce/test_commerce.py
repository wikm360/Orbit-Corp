"""Commerce module: access, stock rules, profit and exports."""

import asyncio
import io

import pytest
from openpyxl import load_workbook

from app.core.config import get_settings
from app.main import app

API = "/api/v1/commerce"


@pytest.fixture(autouse=True)
def _commerce_routes():
    from app.features.commerce.router import router

    prefix = get_settings().api_prefix
    if not any(getattr(r, "path", "").startswith(f"{prefix}/commerce") for r in app.routes):
        app.include_router(router, prefix=prefix)


async def _register(client, email):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _root(client):
    return (await _register(client, "root-com@example.com"))[0]


async def _post(client, headers, path, body, status=201):
    response = await client.post(f"{API}/{path}", json=body, headers=headers)
    assert response.status_code == status, response.text
    return response.json()


async def _seed(client, headers):
    """Two lots of one product at different prices, like the original spreadsheet."""
    product = await _post(client, headers, "products", {"name": "پودر کاکائو s9"})
    supplier = await _post(client, headers, "parties", {"name": "دانا سپند"})
    buyer = await _post(client, headers, "parties", {"name": "خریدار یک"})
    lots = []
    for date, quantity, price in (("1405/09/18", "1000", "24500000"), ("1405/10/8", "1075", "24200000")):
        lots.append(await _post(client, headers, "purchases", {
            "product_id": product["id"], "supplier_id": supplier["id"], "date": date,
            "quantity": quantity, "unit_price": price,
        }))
    return product, supplier, buyer, lots


def _sale(product, buyer, *allocations, date="1405/10/10", price="30000000", **extra):
    return {
        "product_id": product["id"], "buyer_id": buyer["id"], "date": date, "unit_price": price,
        "allocations": [{"purchase_id": lot["id"], "quantity": q} for lot, q in allocations], **extra,
    }


async def _remaining(client, headers, product):
    rows = (await client.get(f"{API}/lots", params={"product_id": product["id"]}, headers=headers)).json()
    return [float(r["remaining_quantity"]) for r in rows]


@pytest.mark.asyncio
async def test_amounts_sale_over_two_lots_and_stock(client):
    root = await _root(client)
    product, _, buyer, (first, second) = await _seed(client, root)
    assert (float(first["amount"]), float(first["vat_amount"]), float(first["total"])) == (24.5e9, 2.45e9, 26.95e9)
    assert second["date"] == "1405/10/08"  # zero-padded

    sale = await _post(client, root, "sales", _sale(product, buyer, (first, "1000"), (second, "200")))
    assert float(sale["quantity"]) == 1200
    assert float(sale["amount"]) == 36e9
    assert float(sale["cost"]) == 24.5e9 + 200 * 24.2e6
    assert float(sale["profit"]) == 36e9 - float(sale["cost"])
    assert await _remaining(client, root, product) == [875]

    overview = (await client.get(f"{API}/stock", headers=root)).json()
    row = overview["items"][0]
    assert (float(row["purchased_quantity"]), float(row["sold_quantity"]), float(row["remaining_quantity"])) == (2075, 1200, 875)
    assert float(row["stock_value"]) == 875 * 24.2e6
    assert float(overview["profit"]) == float(sale["profit"])
    assert (overview["purchases_missing_doc"], overview["sales_missing_doc"]) == (2, 1)

    ledger = (await client.get(f"{API}/products/{product['id']}/ledger", headers=root)).json()
    assert [float(e["balance"]) for e in ledger["entries"]] == [1000, 2075, 875]
    page = (await client.get(f"{API}/sales", params={"order_by": "profit", "q": "كاكائو"}, headers=root)).json()
    assert page["total"] == 1 and float(page["summary"]["profit"]) == float(sale["profit"])


@pytest.mark.asyncio
async def test_cannot_oversell_sell_before_purchase_or_use_foreign_lot(client):
    root = await _root(client)
    product, supplier, buyer, (first, second) = await _seed(client, root)
    await _post(client, root, "sales", _sale(product, buyer, (first, "1001")), status=409)
    await _post(client, root, "sales", _sale(product, buyer, (second, "1"), date="1405/10/07"), status=409)
    await _post(client, root, "sales", _sale(product, buyer, (first, "1"), (first, "1")), status=400)
    other = await _post(client, root, "products", {"name": "پودر نارگیل"})
    await _post(client, root, "sales", _sale(other, buyer, (first, "1")), status=400)
    await _post(client, root, "sales", _sale(product, buyer, (first, "1"), date="1405/13/01"), status=400)
    assert await _remaining(client, root, product) == [1000, 1075]


@pytest.mark.asyncio
async def test_concurrent_sales_cannot_oversell_a_lot(client):
    root = await _root(client)
    product, _, buyer, (first, _) = await _seed(client, root)
    responses = await asyncio.gather(*[
        client.post(f"{API}/sales", json=_sale(product, buyer, (first, "600")), headers=root) for _ in range(3)
    ])
    assert sorted(r.status_code for r in responses) == [201, 409, 409]


@pytest.mark.asyncio
async def test_edit_and_void_rules(client):
    root = await _root(client)
    product, supplier, buyer, (first, second) = await _seed(client, root)
    sale = await _post(client, root, "sales", _sale(product, buyer, (first, "800")))

    # Editing a sale counts its own quantity as available again.
    lots = (await client.get(f"{API}/lots", params={"product_id": product["id"], "sale_id": sale["id"]}, headers=root)).json()
    assert float(lots[0]["remaining_quantity"]) == 1000
    edited = await client.put(f"{API}/sales/{sale['id']}", json=_sale(product, buyer, (first, "1000"), (second, "5")), headers=root)
    assert edited.status_code == 200, edited.text
    assert float(edited.json()["quantity"]) == 1005

    body = {"product_id": product["id"], "supplier_id": supplier["id"], "date": "1405/09/18", "quantity": "999", "unit_price": "1"}
    assert (await client.put(f"{API}/purchases/{first['id']}", json=body, headers=root)).status_code == 409
    late = {**body, "quantity": "1000", "date": "1405/11/01"}
    assert (await client.put(f"{API}/purchases/{first['id']}", json=late, headers=root)).status_code == 409
    assert (await client.delete(f"{API}/purchases/{first['id']}", headers=root)).status_code == 409

    assert (await client.delete(f"{API}/sales/{sale['id']}", headers=root)).status_code == 204
    assert await _remaining(client, root, product) == [1000, 1075]
    assert (await client.get(f"{API}/sales", headers=root)).json()["total"] == 0
    assert (await client.delete(f"{API}/purchases/{first['id']}", headers=root)).status_code == 204
    assert await _remaining(client, root, product) == [1075]


@pytest.mark.asyncio
async def test_names_are_unique_after_normalisation_and_used_ones_stay(client):
    root = await _root(client)
    product, supplier, *_ = await _seed(client, root)
    await _post(client, root, "products", {"name": "  پودر  كاكائو s9 "}, status=409)
    assert (await client.delete(f"{API}/products/{product['id']}", headers=root)).status_code == 409
    assert (await client.delete(f"{API}/parties/{supplier['id']}", headers=root)).status_code == 409
    typo = await _post(client, root, "parties", {"name": "اشتباه"})
    assert (await client.delete(f"{API}/parties/{typo['id']}", headers=root)).status_code == 204


@pytest.mark.asyncio
async def test_doc_number_bulk_and_filter(client):
    root = await _root(client)
    *_, lots = await _seed(client, root)
    ids = [lot["id"] for lot in lots]
    await _post(client, root, "doc-number", {"kind": "purchase", "ids": ids[:1], "doc_no": "1520"}, status=200)
    missing = (await client.get(f"{API}/purchases", params={"missing_doc": True}, headers=root)).json()
    assert [p["id"] for p in missing["items"]] == ids[1:]


@pytest.mark.asyncio
async def test_access_read_and_write_are_separate(client):
    root = await _root(client)
    user, user_id = await _register(client, "clerk-com@example.com")
    assert (await client.get(f"{API}/stock", headers=user)).status_code == 403

    grant = f"/api/v1/admin/users/{user_id}/capabilities/commerce.read"
    assert (await client.put(grant, json={"enabled": True}, headers=root)).status_code == 200
    assert (await client.get(f"{API}/stock", headers=user)).status_code == 200
    await _post(client, user, "products", {"name": "x"}, status=403)

    grant = f"/api/v1/admin/users/{user_id}/capabilities/commerce.write"
    assert (await client.put(grant, json={"enabled": True}, headers=root)).status_code == 200
    await _post(client, user, "products", {"name": "x"})


@pytest.mark.asyncio
async def test_exports_match_the_data_and_merge_purchase_cells(client):
    root = await _root(client)
    product, _, buyer, (first, _) = await _seed(client, root)
    await _post(client, root, "sales", _sale(product, buyer, (first, "100")))
    await _post(client, root, "sales", _sale(product, buyer, (first, "50"), doc_no="=1+1"))

    response = await client.get(f"{API}/export/workbook", headers=root)
    assert response.status_code == 200
    wb = load_workbook(io.BytesIO(response.content))
    assert wb.sheetnames == ["دفتر خرید و فروش", "خرید", "تولید", "فروش", "موجودی"]
    book = wb["دفتر خرید و فروش"]
    assert "A2:A3" in {str(r) for r in book.merged_cells.ranges}
    assert book["P2"].value == 850  # remaining of the first lot
    assert "'=1+1" in [c.value for c in wb["فروش"]["M"]]

    for kind in ("purchases", "sales", "stock"):
        assert (await client.get(f"{API}/export/{kind}", headers=root)).status_code == 200


@pytest.mark.asyncio
async def test_production_lot_with_unknown_cost_keeps_profit_unknown_until_priced(client):
    root = await _root(client)
    product = await _post(client, root, "products", {"name": "آسفالت توپکا", "unit": "تن"})
    buyer = await _post(client, root, "parties", {"name": "خریدار آسفالت"})
    body = {"source": "production", "product_id": product["id"], "date": "1405/10/05", "quantity": "80"}
    lot = await _post(client, root, "purchases", body)
    assert (lot["unit_price"], lot["total"], lot["supplier_name"]) == (None, None, "تولید خودمان")

    sale = await _post(client, root, "sales", _sale(product, buyer, (lot, "30"), price="15000000"))
    assert (sale["cost"], sale["profit"]) == (None, None)
    page = (await client.get(f"{API}/sales", params={"order_by": "profit"}, headers=root)).json()
    assert (float(page["summary"]["profit"]), page["summary"]["unknown_cost"]) == (0, 1)
    overview = (await client.get(f"{API}/stock", headers=root)).json()
    assert float(overview["items"][0]["unpriced_quantity"]) == 50
    assert (overview["sales_unknown_cost"], overview["purchases_missing_doc"]) == (1, 0)
    assert float(overview["purchase_amount"]) == 0
    assert (await client.get(f"{API}/export/workbook", headers=root)).status_code == 200

    # The cost arrives later: profit appears on the already-recorded sale.
    priced = await client.put(f"{API}/purchases/{lot['id']}", json={**body, "unit_price": "12000000"}, headers=root)
    assert priced.status_code == 200, priced.text
    sale = (await client.get(f"{API}/sales/{sale['id']}", headers=root)).json()
    assert float(sale["profit"]) == 30 * 3_000_000


@pytest.mark.asyncio
async def test_purchase_needs_supplier_and_price_and_source_is_fixed(client):
    root = await _root(client)
    product, supplier, _, (first, _) = await _seed(client, root)
    await _post(client, root, "purchases", {"product_id": product["id"], "date": "1405/10/01", "quantity": "1"}, status=422)
    as_production = {"source": "production", "product_id": product["id"], "date": "1405/09/18", "quantity": "1000"}
    assert (await client.put(f"{API}/purchases/{first['id']}", json=as_production, headers=root)).status_code == 400
    only = (await client.get(f"{API}/purchases", params={"source": "production"}, headers=root)).json()
    assert only["total"] == 0
