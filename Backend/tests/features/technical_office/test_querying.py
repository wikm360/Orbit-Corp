"""Server-side sort / column filters / whole-set totals of the three lists, facets and bulk workflow."""

import pytest

from tests.features.technical_office.conftest import make_super_admin_and_user
from tests.features.technical_office.test_api import _contract, _income, _statement

BASE = "/api/v1/technical-office"


async def _seed_contracts(client, root):
    a = await _contract(client, root, contract_no="A-1", contractor_company="شرکت الف", project_name="پروژه آلفا", province="کرمان",
                        employer="راه و شهرسازی", amount="300", contract_date="1402/1/5")
    b = await _contract(client, root, contract_no="B-2", contractor_company="شرکت ب", project_name="پروژه بتا", province="فارس",
                        employer="شهرداری همدان", amount="100", contract_date="1403/12/20", status="closed")
    c = await _contract(client, root, contract_no="C-3", contractor_company="شرکت الف", project_name="پروژه گاما", province="کرمان",
                        employer="راه و شهرسازی", amount="200", contract_date="1404/06/01", status="cancelled")
    return a, b, c


@pytest.mark.asyncio
async def test_contracts_sort_filters_summary_and_facets(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    await _seed_contracts(client, root)

    by_amount = (await client.get(f"{BASE}/contracts?order_by=amount&order=asc", headers=root)).json()
    assert [i["contract_no"] for i in by_amount["items"]] == ["B-2", "C-3", "A-1"]
    by_date = (await client.get(f"{BASE}/contracts?order_by=contract_date&order=desc", headers=root)).json()
    assert [i["contract_no"] for i in by_date["items"]] == ["C-3", "B-2", "A-1"]  # `1402/1/5` is padded before comparing

    # Partial match on free-text columns (province used to be exact-match only).
    assert (await client.get(f"{BASE}/contracts?province=کرم", headers=root)).json()["total"] == 2
    assert (await client.get(f"{BASE}/contracts?contractor_company=الف&status=active,cancelled", headers=root)).json()["total"] == 2
    assert (await client.get(f"{BASE}/contracts?amount_min=150&amount_max=250", headers=root)).json()["items"][0]["contract_no"] == "C-3"
    ranged = (await client.get(f"{BASE}/contracts?date_from=1403/01/01&date_to=1404/12/29", headers=root)).json()
    assert {i["contract_no"] for i in ranged["items"]} == {"B-2", "C-3"}
    assert (await client.get(f"{BASE}/contracts?q=شرکت ب", headers=root)).json()["total"] == 1  # q now also searches the company

    page = (await client.get(f"{BASE}/contracts?limit=1&order_by=contract_no", headers=root)).json()
    assert len(page["items"]) == 1 and page["total"] == 3
    # Totals cover the whole filtered set, not just the page.
    assert page["summary"] == {"total_count": 3, "active_count": 1, "closed_count": 1, "cancelled_count": 1, "amount_total": "600.00"}
    filtered = (await client.get(f"{BASE}/contracts?province=کرمان&limit=1", headers=root)).json()
    assert filtered["summary"]["total_count"] == 2 and filtered["summary"]["amount_total"] == "500.00"

    # Several columns at once: company first, then amount inside each company.
    asc_asc = (await client.get(f"{BASE}/contracts?order_by=contractor_company,amount&order=asc,asc", headers=root)).json()
    assert [i["contract_no"] for i in asc_asc["items"]] == ["C-3", "A-1", "B-2"]
    asc_desc = (await client.get(f"{BASE}/contracts?order_by=contractor_company,amount&order=asc,desc", headers=root)).json()
    assert [i["contract_no"] for i in asc_desc["items"]] == ["A-1", "C-3", "B-2"]
    assert (await client.get(f"{BASE}/contracts?order_by=amount,nope", headers=root)).status_code == 400
    assert (await client.get(f"{BASE}/contracts?order_by=nope", headers=root)).status_code == 400
    assert (await client.get(f"{BASE}/contracts?date_from=garbage", headers=root)).status_code == 400

    facets = (await client.get(f"{BASE}/contracts/facets", headers=root)).json()
    assert facets["provinces"] == ["فارس", "کرمان"]
    assert facets["contractor_companies"] == ["شرکت الف", "شرکت ب"]
    assert facets["employers"] == ["راه و شهرسازی", "شهرداری همدان"]

    export = await client.get(f"{BASE}/contracts/export?format=csv&province=فارس&order_by=amount", headers=root)
    assert export.status_code == 200 and "B-2" in export.text and "A-1" not in export.text


@pytest.mark.asyncio
async def test_statements_filters_sort_and_whole_set_summary(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    a, b, _ = await _seed_contracts(client, root)
    s1 = await _statement(client, root, a["id"], type="وضعیت", statement_no="1", amount="100", period_from="1404/01/01", period_to="1404/01/31")
    s2 = await _statement(client, root, a["id"], type="تعدیل", statement_no="2", amount="500", period_from="1404/02/01", period_to="1404/02/31",
                          contractor_approved=True, consultant_approved=True, employer_approved=True, is_final=True)
    s3 = await _statement(client, root, b["id"], type="وضعیت", statement_no="3", amount="300", period_from="1404/03/01", period_to="1404/3/30",
                          contractor_approved=True)

    page = (await client.get(f"{BASE}/statements?order_by=amount&order=desc&limit=2", headers=root)).json()
    assert [i["id"] for i in page["items"]] == [s2["id"], s3["id"]] and page["total"] == 3
    assert page["summary"]["total_count"] == 3 and page["summary"]["total_amount"] == "900.00"
    typed = {row["type"]: row for row in page["summary"]["by_type"]}
    assert typed["تعدیل"]["final_count"] == 1 and typed["تعدیل"]["final_amount"] == "500.00"
    assert typed["وضعیت"]["count"] == 2 and typed["وضعیت"]["final_count"] == 0

    assert (await client.get(f"{BASE}/statements?type=وضعیت,تعدیل", headers=root)).json()["total"] == 3
    assert (await client.get(f"{BASE}/statements?amount_min=200&amount_max=400", headers=root)).json()["items"][0]["id"] == s3["id"]
    assert (await client.get(f"{BASE}/statements?project_name=بتا", headers=root)).json()["total"] == 1
    assert (await client.get(f"{BASE}/statements?contractor_company=الف", headers=root)).json()["total"] == 2
    assert (await client.get(f"{BASE}/statements?statement_no=2", headers=root)).json()["items"][0]["id"] == s2["id"]
    assert (await client.get(f"{BASE}/statements?period_from=1404/03/01", headers=root)).json()["items"][0]["id"] == s3["id"]
    # approval chain: s1 waits on the contractor, s3 on the consultant, s2 is fully approved.
    assert [i["id"] for i in (await client.get(f"{BASE}/statements?approval=pending_contractor", headers=root)).json()["items"]] == [s1["id"]]
    assert [i["id"] for i in (await client.get(f"{BASE}/statements?approval=pending_consultant", headers=root)).json()["items"]] == [s3["id"]]
    assert [i["id"] for i in (await client.get(f"{BASE}/statements?approval=approved", headers=root)).json()["items"]] == [s2["id"]]
    assert (await client.get(f"{BASE}/statements?approval=pending", headers=root)).json()["total"] == 2
    assert (await client.get(f"{BASE}/statements?approval=bogus", headers=root)).status_code == 400

    by_company = (await client.get(f"{BASE}/statements?order_by=contractor_company&order=asc", headers=root)).json()
    assert by_company["items"][-1]["id"] == s3["id"]

    # The grouped view keeps working with the shared conditions.
    grouped = (await client.get(f"{BASE}/statements/grouped?type=تعدیل", headers=root)).json()
    assert grouped["total"] == 1 and grouped["summary"]["total_count"] == 1

    export = await client.get(f"{BASE}/statements/export?format=csv&approval=approved", headers=root)
    assert export.status_code == 200 and export.text.count("\n") <= 3


@pytest.mark.asyncio
async def test_incomes_filters_sort_summary_and_bulk_workflow(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    a, b, _ = await _seed_contracts(client, root)
    sa = await _statement(client, root, a["id"], type="وضعیت", statement_no="1", amount="1000")
    sb = await _statement(client, root, b["id"], type="تعدیل", statement_no="2", amount="2000")
    i1 = await _income(client, root, sa["id"], gross_amount="1000", letter_no="L-1", letter_date="1404/01/10")
    i2 = await _income(client, root, sa["id"], gross_amount="3000", letter_no="L-2", letter_date="1404/5/2")
    i3 = await _income(client, root, sb["id"], gross_amount="2000", letter_no="L-3", letter_date="1404/06/15")

    page = (await client.get(f"{BASE}/incomes?order_by=gross_amount&order=desc&limit=2", headers=root)).json()
    assert [i["id"] for i in page["items"]] == [i2["id"], i3["id"]] and page["total"] == 3
    assert page["summary"]["total_count"] == 3 and page["summary"]["gross_total"] == "6000.00"
    assert page["summary"]["draft_count"] == 3 and page["summary"]["final_count"] == 0
    by_type = {row["type"]: row for row in page["summary"]["by_type"]}
    assert by_type["وضعیت"]["total_count"] == 2 and by_type["وضعیت"]["gross_total"] == "4000.00"
    assert by_type["تعدیل"]["total_count"] == 1 and by_type["مابه‌التفاوت"]["total_count"] == 0
    assert page["summary"]["final_gross_total"] == "0" or page["summary"]["final_gross_total"] == "0.00"

    assert (await client.get(f"{BASE}/incomes?contract_id={b['id']}", headers=root)).json()["total"] == 1
    assert (await client.get(f"{BASE}/incomes?statement_id={sa['id']}", headers=root)).json()["total"] == 2
    assert (await client.get(f"{BASE}/incomes?q=بتا", headers=root)).json()["total"] == 1  # q reaches the contract's project name
    assert (await client.get(f"{BASE}/incomes?letter_no=L-2", headers=root)).json()["items"][0]["id"] == i2["id"]
    assert (await client.get(f"{BASE}/incomes?statement_type=تعدیل", headers=root)).json()["total"] == 1
    assert (await client.get(f"{BASE}/incomes?gross_min=1500&gross_max=2500", headers=root)).json()["items"][0]["id"] == i3["id"]
    assert (await client.get(f"{BASE}/incomes?date_from=1404/05/01&date_to=1404/05/31", headers=root)).json()["items"][0]["id"] == i2["id"]
    assert (await client.get(f"{BASE}/incomes?order_by=bogus", headers=root)).status_code == 400

    done = await client.post(f"{BASE}/incomes/bulk-workflow", json={"income_ids": [i1["id"], i2["id"]], "action": "finalize"}, headers=root)
    assert done.status_code == 200 and done.json() == {"updated": 2, "missing": []}
    assert (await client.get(f"{BASE}/incomes?workflow_status=final", headers=root)).json()["total"] == 2
    summary = (await client.get(f"{BASE}/incomes", headers=root)).json()["summary"]
    assert summary["final_count"] == 2 and summary["draft_count"] == 1
    assert summary["final_gross_total"] == "4000.00"  # i1 (1000) + i2 (3000) were finalized
    assert {row["type"]: row["final_gross_total"] for row in summary["by_type"]}["وضعیت"] == "4000.00"

    ghost = "00000000-0000-0000-0000-000000000001"
    undone = await client.post(f"{BASE}/incomes/bulk-workflow", json={"income_ids": [i1["id"], ghost], "action": "unfinalize"}, headers=root)
    assert undone.json() == {"updated": 1, "missing": [ghost]}
    assert (await client.post(f"{BASE}/incomes/bulk-workflow", json={"income_ids": [], "action": "finalize"}, headers=root)).status_code == 422

    export = await client.get(f"{BASE}/incomes/export?format=csv&workflow_status=final&order_by=gross_amount", headers=root)
    assert export.status_code == 200 and "L-2" in export.text and "L-3" not in export.text
