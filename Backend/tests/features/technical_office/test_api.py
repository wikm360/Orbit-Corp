"""CRUD, uniqueness, parent ownership, cumulative snapshot, overrides and exports via the API."""

import csv
import io

import openpyxl
import pytest

from app.features.technical_office.export import CONTRACT_COLUMNS, INCOME_COLUMNS, STATEMENT_COLUMNS
from tests.features.technical_office.conftest import make_super_admin_and_user

GOLDEN_GROSS = "67406063782"


async def _contract(client, headers, **overrides):
    payload = {"contract_no": "15487", "contractor_company": "شرکت محورگستر شرق", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب", **overrides}
    response = await client.post("/api/v1/technical-office/contracts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def _statement(client, headers, contract_id, **overrides):
    payload = {"type": "تعدیل", "statement_no": "قطعی", "amount": GOLDEN_GROSS, **overrides}
    response = await client.post(f"/api/v1/technical-office/contracts/{contract_id}/statements", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def _income(client, headers, statement_id, **overrides):
    payload = {"gross_amount": GOLDEN_GROSS, **overrides}
    response = await client.post(f"/api/v1/technical-office/statements/{statement_id}/incomes", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_contract_crud_filters_and_pagination(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    first = await _contract(client, root, contract_no="A-1", province="کرمان", employer="راه و شهرسازی")
    second = await _contract(client, root, contract_no="B-2", province="فارس", employer="شهرداری همدان", status="closed")

    page = (await client.get("/api/v1/technical-office/contracts", headers=root)).json()
    assert page["total"] == 2 and {i["contract_no"] for i in page["items"]} == {"A-1", "B-2"}
    assert page["items"][0]["display_name"] == "بم - زاهدان - میرجاوه قطعه 3-ب"

    assert (await client.get("/api/v1/technical-office/contracts?province=کرمان", headers=root)).json()["total"] == 1
    assert (await client.get("/api/v1/technical-office/contracts?status=closed", headers=root)).json()["items"][0]["id"] == second["id"]
    assert (await client.get("/api/v1/technical-office/contracts?q=A-1", headers=root)).json()["total"] == 1
    assert (await client.get("/api/v1/technical-office/contracts?limit=1", headers=root)).json()["total"] == 2

    detail = (await client.get(f"/api/v1/technical-office/contracts/{first['id']}", headers=root)).json()
    assert detail["statement_count"] == 0 and detail["final_gross_total"] == "0"

    patched = await client.patch(
        f"/api/v1/technical-office/contracts/{second['id']}", json={"status": "cancelled"}, headers=root
    )
    assert patched.status_code == 200 and patched.json()["status"] == "cancelled"

    deleted = await client.delete(f"/api/v1/technical-office/contracts/{second['id']}", headers=root)
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/technical-office/contracts/{second['id']}", headers=root)).status_code == 404


@pytest.mark.asyncio
async def test_contract_uniqueness_and_project_validation(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    await _contract(client, root, contract_no="16/5497")
    duplicate = await client.post(
        "/api/v1/technical-office/contracts",
        json={"contract_no": "16/5497", "contractor_company": "شرکت محورگستر شرق"},
        headers=root,
    )
    assert duplicate.status_code == 409
    # Same number at another company is a different contract.
    other = await client.post(
        "/api/v1/technical-office/contracts",
        json={"contract_no": "16/5497", "contractor_company": "شرکت جهاد نصر کرمان"},
        headers=root,
    )
    assert other.status_code == 201

    missing_project = await client.post(
        "/api/v1/technical-office/contracts",
        json={"contract_no": "X", "contractor_company": "شرکت محورگستر شرق", "project_id": "00000000-0000-0000-0000-000000000000"},
        headers=root,
    )
    assert missing_project.status_code == 404


@pytest.mark.asyncio
async def test_statement_crud_uniqueness_and_three_step_approvals(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    statement = await _statement(client, root, contract["id"], statement_no="1", is_final=False)
    assert statement["type"] == "تعدیل"

    duplicate = await client.post(
        f"/api/v1/technical-office/contracts/{contract['id']}/statements",
        json={"type": "تعدیل", "statement_no": "1", "amount": "1"},
        headers=root,
    )
    assert duplicate.status_code == 409  # same (contract, type, statement_no)

    missing = await client.post(
        "/api/v1/technical-office/contracts/00000000-0000-0000-0000-000000000000/statements",
        json={"type": "وضعیت", "statement_no": "1", "amount": "1"},
        headers=root,
    )
    assert missing.status_code == 404

    # Ticking an approval without an explicit date stamps it server-side.
    updated = await client.patch(
        f"/api/v1/technical-office/statements/{statement['id']}",
        json={"contractor_approved": True},
        headers=root,
    )
    body = updated.json()
    assert body["contractor_approved"] is True and body["contractor_approved_at"] is not None
    unticked = await client.patch(
        f"/api/v1/technical-office/statements/{statement['id']}",
        json={"contractor_approved": False},
        headers=root,
    )
    assert unticked.json()["contractor_approved"] is False and unticked.json()["contractor_approved_at"] is None

    listed = (await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements", headers=root)).json()
    assert len(listed) == 1 and listed[0]["contract_no"] == "15487"
    global_page = (await client.get("/api/v1/technical-office/statements?contract_id=" + contract["id"], headers=root)).json()
    assert global_page["total"] == 1 and global_page["items"][0]["contractor_company"] == "شرکت محورگستر شرق"

    deleted = await client.delete(f"/api/v1/technical-office/statements/{statement['id']}", headers=root)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_income_golden_amounts_snapshot_and_finalize(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    statement = await _statement(client, root, contract["id"])

    first = await _income(client, root, statement["id"], letter_no="1405-د-055")
    assert first["insurance_amount"] == "1078497021.00" or float(first["insurance_amount"]) == 1078497021
    assert int(float(first["net_paid_amount"])) == 59586960383
    assert int(float(first["net_receivable_amount"])) == 66327566761
    assert int(float(first["cumulative_gross_before"])) == 0

    finalized = await client.post(f"/api/v1/technical-office/incomes/{first['id']}/finalize", headers=root)
    assert finalized.json()["workflow_status"] == "final"

    second = await _income(client, root, statement["id"], letter_no="1405-د-056")
    assert int(float(second["cumulative_gross_before"])) == 67406063782  # snapshot of the previous FINAL row

    summary = (await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/income-summary", headers=root)).json()
    assert summary["total_count"] == 2 and summary["final_count"] == 1 and summary["draft_count"] == 1
    assert int(float(summary["final_net_receivable_total"])) == 66327566761

    detail = (await client.get(f"/api/v1/technical-office/contracts/{contract['id']}", headers=root)).json()
    assert detail["statement_count"] == 1
    assert int(float(detail["final_gross_total"])) == 67406063782
    assert int(float(detail["final_net_total"])) == 66327566761

    unfinalized = await client.post(f"/api/v1/technical-office/incomes/{first['id']}/unfinalize", headers=root)
    assert unfinalized.json()["workflow_status"] == "draft"

    listed = (await client.get(f"/api/v1/technical-office/statements/{statement['id']}/incomes", headers=root)).json()
    assert {i["letter_no"] for i in listed} == {"1405-د-055", "1405-د-056"}
    filtered = (await client.get("/api/v1/technical-office/incomes?workflow_status=final", headers=root)).json()
    assert filtered["total"] == 0  # everything was unfinalized above
    by_letter = (await client.get("/api/v1/technical-office/incomes?q=056", headers=root)).json()
    assert by_letter["total"] == 1


@pytest.mark.asyncio
async def test_income_cumulative_snapshot_is_separate_per_statement_type(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    status_1 = await _statement(client, root, contract["id"], type="وضعیت", statement_no="1", amount="1000")
    adjustment_1 = await _statement(client, root, contract["id"], type="تعدیل", statement_no="1", amount="500")
    status_2 = await _statement(client, root, contract["id"], type="وضعیت", statement_no="2", amount="800")
    adjustment_2 = await _statement(client, root, contract["id"], type="تعدیل", statement_no="2", amount="300")

    status_first = await _income(client, root, status_1["id"], gross_amount="1000")
    assert int(float(status_first["cumulative_gross_before"])) == 0
    await client.post(f"/api/v1/technical-office/incomes/{status_first['id']}/finalize", headers=root)

    adjustment_first = await _income(client, root, adjustment_1["id"], gross_amount="500")
    assert int(float(adjustment_first["cumulative_gross_before"])) == 0
    await client.post(f"/api/v1/technical-office/incomes/{adjustment_first['id']}/finalize", headers=root)

    status_second = await _income(client, root, status_2["id"], gross_amount="800")
    adjustment_second = await _income(client, root, adjustment_2["id"], gross_amount="300")
    assert int(float(status_second["cumulative_gross_before"])) == 1000
    assert int(float(adjustment_second["cumulative_gross_before"])) == 500

    await client.post(f"/api/v1/technical-office/incomes/{status_first['id']}/unfinalize", headers=root)
    status_rows = (await client.get(f"/api/v1/technical-office/statements/{status_2['id']}/incomes", headers=root)).json()
    assert int(float(status_rows[0]["cumulative_gross_before"])) == 0
    await client.post(f"/api/v1/technical-office/incomes/{status_first['id']}/finalize", headers=root)
    await client.patch(
        f"/api/v1/technical-office/incomes/{status_first['id']}", json={"gross_amount": "1200"}, headers=root
    )
    status_rows = (await client.get(f"/api/v1/technical-office/statements/{status_2['id']}/incomes", headers=root)).json()
    adjustment_rows = (await client.get(f"/api/v1/technical-office/statements/{adjustment_2['id']}/incomes", headers=root)).json()
    assert int(float(status_rows[0]["cumulative_gross_before"])) == 1200
    assert int(float(adjustment_rows[0]["cumulative_gross_before"])) == 500


@pytest.mark.asyncio
async def test_income_cumulative_migration_repairs_existing_mixed_type_snapshots(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    status_1 = await _statement(client, root, contract["id"], type="وضعیت", statement_no="1", amount="100")
    adjustment_1 = await _statement(client, root, contract["id"], type="تعدیل", statement_no="1", amount="20")
    status_2 = await _statement(client, root, contract["id"], type="وضعیت", statement_no="2", amount="50")
    adjustment_2 = await _statement(client, root, contract["id"], type="تعدیل", statement_no="2", amount="30")

    incomes = []
    for statement, gross in ((status_1, "100"), (adjustment_1, "20"), (status_2, "50"), (adjustment_2, "30")):
        income = await _income(client, root, statement["id"], gross_amount=gross)
        await client.post(f"/api/v1/technical-office/incomes/{income['id']}/finalize", headers=root)
        incomes.append(income)

    from sqlalchemy import select, update

    from app.features.technical_office.models import ToIncomeRegistration

    # Recreate the historical all-types snapshots: status 2 included adjustment 1, and adjustment 2 included both.
    for income, wrong_total in zip(incomes, (0, 100, 120, 170)):
        await db_session.execute(
            update(ToIncomeRegistration)
            .where(ToIncomeRegistration.id == income["id"])
            .values(cumulative_gross_before=wrong_total)
        )
    await db_session.commit()

    import importlib.util
    from pathlib import Path

    migration_path = Path(__file__).resolve().parents[3] / "alembic/versions/0050_income_cumulative_by_statement_type.py"
    spec = importlib.util.spec_from_file_location("income_cumulative_migration", migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    connection = await db_session.connection()
    await connection.run_sync(migration._backfill)
    await db_session.commit()

    snapshots = dict(
        (await db_session.execute(
            select(ToIncomeRegistration.id, ToIncomeRegistration.cumulative_gross_before)
            .where(ToIncomeRegistration.id.in_([income["id"] for income in incomes]))
        )).all()
    )
    snapshots = {str(income_id): total for income_id, total in snapshots.items()}
    assert [int(snapshots[income["id"]]) for income in incomes] == [0, 0, 100, 20]


@pytest.mark.asyncio
async def test_income_update_recomputes_unoverridden_amounts_keeps_manual_overrides(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    statement = await _statement(client, root, contract["id"])

    # Manual override of insurance on create: explicit amount wins over the computed 1.6%.
    income = await _income(client, root, statement["id"], gross_amount="1000", insurance_amount="500")
    assert int(float(income["insurance_amount"])) == 500
    assert int(float(income["net_paid_amount"])) == 1000 - 500 - 100  # goodwork 10% still computed

    # Raising gross recomputes the non-overridden goodwork but keeps the manual insurance.
    updated = await client.patch(
        f"/api/v1/technical-office/incomes/{income['id']}", json={"gross_amount": "2000"}, headers=root
    )
    assert int(float(updated.json()["insurance_amount"])) == 500  # manual override survives
    assert int(float(updated.json()["goodwork_amount"])) == 200  # recomputed from the new gross
    assert int(float(updated.json()["net_paid_amount"])) == 2000 - 500 - 200

    # Changing a rate recomputes the non-overridden deduction.
    updated = await client.patch(
        f"/api/v1/technical-office/incomes/{income['id']}", json={"goodwork_rate": "5"}, headers=root
    )
    assert int(float(updated.json()["goodwork_amount"])) == 100


@pytest.mark.asyncio
async def test_income_parent_and_missing_resources(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    missing = await client.post(
        "/api/v1/technical-office/statements/00000000-0000-0000-0000-000000000000/incomes",
        json={"gross_amount": "1"},
        headers=root,
    )
    assert missing.status_code == 404
    assert (await client.patch("/api/v1/technical-office/incomes/00000000-0000-0000-0000-000000000000", json={"gross_amount": "1"}, headers=root)).status_code == 404
    assert (await client.post("/api/v1/technical-office/incomes/00000000-0000-0000-0000-000000000000/finalize", headers=root)).status_code == 404


@pytest.mark.asyncio
async def test_exports_csv_bom_and_xlsx_roundtrip(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root, contract_no="CCP-GS-1400-477", contractor_company="شرکت محور گستر نصر")
    statement = await _statement(client, root, contract["id"], type="وضعیت", statement_no="1")
    await _income(client, root, statement["id"], letter_no="1405-د-056")

    csv_bytes = (await client.get("/api/v1/technical-office/contracts/export?format=csv", headers=root)).content
    assert csv_bytes.startswith(b"\xef\xbb\xbf")  # utf-8-sig BOM for Excel FA
    lines = csv_bytes.decode("utf-8-sig").splitlines()
    header_cells = next(csv.reader([lines[0]]))
    assert header_cells == CONTRACT_COLUMNS
    assert any("CCP-GS-1400-477" in line for line in lines[1:])
    # Filters apply to the export too.
    empty = (await client.get("/api/v1/technical-office/contracts/export?q=does-not-exist", headers=root)).content
    assert len(empty.decode("utf-8-sig").splitlines()) == 1  # header only

    xlsx_bytes = (await client.get("/api/v1/technical-office/contracts/export?format=xlsx", headers=root)).content
    workbook = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    sheet = workbook.active
    assert [c.value for c in sheet[1]] == CONTRACT_COLUMNS
    assert sheet.max_row == 2 and sheet.sheet_view.rightToLeft is True

    statements_csv = (await client.get("/api/v1/technical-office/statements/export?format=csv", headers=root)).content
    statement_header = next(csv.reader([statements_csv.decode("utf-8-sig").splitlines()[0]]))
    assert statement_header == STATEMENT_COLUMNS

    incomes_xlsx = (await client.get("/api/v1/technical-office/incomes/export?format=xlsx", headers=root)).content
    income_sheet = openpyxl.load_workbook(io.BytesIO(incomes_xlsx)).active
    assert [c.value for c in income_sheet[1]] == INCOME_COLUMNS
    assert income_sheet.max_row == 2
    row = [c.value for c in income_sheet[2]]
    assert row[INCOME_COLUMNS.index("شماره قرارداد")] == "CCP-GS-1400-477"
    assert int(float(row[INCOME_COLUMNS.index("مبلغ خالص بستانکاری (دریافتی)")])) == 66327566761


@pytest.mark.asyncio
async def test_deleting_contract_cascades(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    from sqlalchemy import func, select

    from app.features.technical_office.models import ToIncomeRegistration, ToStatement

    contract = await _contract(client, root)
    statement = await _statement(client, root, contract["id"])
    await _income(client, root, statement["id"])

    await client.delete(f"/api/v1/technical-office/contracts/{contract['id']}", headers=root)
    assert (await db_session.scalar(select(func.count()).select_from(ToStatement))) == 0
    assert (await db_session.scalar(select(func.count()).select_from(ToIncomeRegistration))) == 0


@pytest.mark.asyncio
async def test_income_letter_identity_is_auto_assigned(client):
    """شماره نامه = «{سال دوره}-د-{شماره درآمد}» (per company+year); تاریخ = صدور (امروز) when blank."""
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root, contract_no="MTN-1032", contractor_company="شرکت محورگستر نصر")
    statement = await _statement(client, root, contract["id"], type="وضعیت", statement_no="1", period_to="1405/08/26")

    first = await _income(client, root, statement["id"])
    assert first["letter_no"] == "1405-د-001", first["letter_no"]
    assert first["letter_date"]  # صدور = today (jalali)
    second = await _income(client, root, statement["id"], letter_no="1405-د-056")
    assert second["letter_no"] == "1405-د-056"  # explicit value wins
    third = await _income(client, root, statement["id"])
    assert third["letter_no"] == "1405-د-057"  # counter continues past the explicit high number

    # Editing with an empty letter_no must NOT wipe the auto-assigned number (the form always posts it).
    edited = await client.patch(
        f"/api/v1/technical-office/incomes/{first['id']}", json={"gross_amount": "2000", "letter_no": ""}, headers=root
    )
    assert edited.json()["letter_no"] == "1405-د-001"


@pytest.mark.asyncio
async def test_statements_grouped_by_contract_summary_covers_whole_filtered_set(client, db_session):
    """Grouped view: contract rows with nested matching statements; the page-end summary
    must aggregate the WHOLE filtered set even when pagination shows a single contract."""
    ((root, _), _) = await make_super_admin_and_user(client)
    contract_a = await _contract(client, root, contract_no="A-1", project_name="پروژه الف")
    contract_b = await _contract(client, root, contract_no="B-2", project_name="پروژه ب")
    await _contract(client, root, contract_no="C-3", project_name="پروژه ج")  # بدون صورت‌وضعیت → نباید بیاید
    first = await _statement(client, root, contract_a["id"], type="وضعیت", statement_no="1", amount="100", is_final=True)
    second = await _statement(client, root, contract_a["id"], type="تعدیل", statement_no="2", amount="50", is_final=False)
    third = await _statement(client, root, contract_b["id"], type="وضعیت", statement_no="3", amount="200", is_final=False)

    # Pin created_at so the default newest-first ordering is deterministic.
    from datetime import datetime, timezone

    from sqlalchemy import update

    from app.features.technical_office.models import ToStatement

    await db_session.execute(
        update(ToStatement).where(ToStatement.id == first["id"]).values(created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    )
    await db_session.execute(
        update(ToStatement)
        .where(ToStatement.id.in_([second["id"], third["id"]]))
        .values(created_at=datetime(2026, 2, 1, tzinfo=timezone.utc))
    )
    await db_session.commit()

    page = (await client.get("/api/v1/technical-office/statements/grouped", headers=root)).json()
    assert page["total"] == 2  # contract rows, not statements; the statement-less contract stays hidden
    assert {g["contract"]["id"] for g in page["items"]} == {contract_a["id"], contract_b["id"]}
    group_a = next(g for g in page["items"] if g["contract"]["id"] == contract_a["id"])
    assert group_a["contract"]["contract_no"] == "A-1"
    assert group_a["statement_count"] == 2 and int(float(group_a["statements_amount"])) == 150
    assert [s["id"] for s in group_a["statements"]] == [first["id"], second["id"]]  # ترتیب پیش‌فرض: وضعیت قبل از تعدیل

    # Pagination runs on contracts, yet the summary still covers all three statements.
    tiny_page = (await client.get("/api/v1/technical-office/statements/grouped?limit=1", headers=root)).json()
    assert len(tiny_page["items"]) == 1 and tiny_page["total"] == 2
    summary = tiny_page["summary"]
    assert summary["total_count"] == 3 and int(float(summary["total_amount"])) == 350
    assert summary["final_count"] == 1 and int(float(summary["final_amount"])) == 100
    assert summary["non_final_count"] == 2 and int(float(summary["non_final_amount"])) == 250
    by_type = {row["type"]: row for row in summary["by_type"]}
    assert by_type["وضعیت"]["count"] == 2 and int(float(by_type["وضعیت"]["amount"])) == 300
    assert by_type["تعدیل"]["count"] == 1 and int(float(by_type["تعدیل"]["amount"])) == 50
    assert by_type["مابه‌التفاوت"]["count"] == 0 and int(float(by_type["مابه‌التفاوت"]["amount"])) == 0

    # Filters restrict both the contract rows and the nested statements.
    by_contract = (
        await client.get(f"/api/v1/technical-office/statements/grouped?contract_id={contract_a['id']}", headers=root)
    ).json()
    assert by_contract["total"] == 1 and by_contract["items"][0]["statement_count"] == 2
    by_type_filter = (await client.get("/api/v1/technical-office/statements/grouped?type=وضعیت", headers=root)).json()
    assert by_type_filter["total"] == 2 and all(g["statement_count"] == 1 for g in by_type_filter["items"])
    assert by_type_filter["summary"]["total_count"] == 2
    by_final = (await client.get("/api/v1/technical-office/statements/grouped?is_final=true", headers=root)).json()
    assert by_final["total"] == 1 and by_final["items"][0]["statement_count"] == 1
    by_q = (await client.get("/api/v1/technical-office/statements/grouped?q=A-1", headers=root)).json()
    assert by_q["total"] == 1 and by_q["summary"]["total_count"] == 2

    # Nested ordering is controllable and the whitelist rejects unknown fields.
    ordered = (
        await client.get(
            f"/api/v1/technical-office/statements/grouped?contract_id={contract_a['id']}&order_by=amount&order=desc",
            headers=root,
        )
    ).json()
    assert [int(float(s["amount"])) for s in ordered["items"][0]["statements"]] == [100, 50]
    assert (await client.get("/api/v1/technical-office/statements/grouped?order_by=bogus", headers=root)).status_code == 400


@pytest.mark.asyncio
async def test_statement_ordering_params_on_flat_and_nested_lists(client, db_session):
    """`order_by`/`order` work on the flat and nested lists; nested default = register order."""
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    older = await _statement(client, root, contract["id"], type="وضعیت", statement_no="1", amount="100")
    newer = await _statement(client, root, contract["id"], type="تعدیل", statement_no="2", amount="300")

    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from app.features.technical_office.models import ToStatement

    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    await db_session.execute(update(ToStatement).where(ToStatement.id == older["id"]).values(created_at=base))
    await db_session.execute(update(ToStatement).where(ToStatement.id == newer["id"]).values(created_at=base + timedelta(days=1)))
    await db_session.commit()

    nested = (await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements", headers=root)).json()
    assert [s["id"] for s in nested] == [older["id"], newer["id"]]  # default = وضعیت before تعدیل
    ascending = (
        await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements?order_by=created_at&order=asc", headers=root)
    ).json()
    assert [s["id"] for s in ascending] == [older["id"], newer["id"]]
    filtered = (
        await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements?type=وضعیت", headers=root)
    ).json()
    assert [s["id"] for s in filtered] == [older["id"]]
    q_filtered = (
        await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements?q=2", headers=root)
    ).json()
    assert [s["id"] for s in q_filtered] == [newer["id"]]
    assert (
        await client.get(f"/api/v1/technical-office/contracts/{contract['id']}/statements?order_by=bogus", headers=root)
    ).status_code == 400

    flat = (await client.get("/api/v1/technical-office/statements?order_by=amount&order=desc", headers=root)).json()
    assert [int(float(s["amount"])) for s in flat["items"]] == [300, 100]
    assert (await client.get("/api/v1/technical-office/statements?order_by=amount&order=sideways", headers=root)).status_code == 400


@pytest.mark.asyncio
async def test_statement_default_order_is_type_section_then_number(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = await _contract(client, root)
    rows = [
        ("تعدیل", "اجرا", "1"),
        ("وضعیت", "مهندسی", "1"),
        ("وضعیت", "اجرا", "10"),
        ("وضعیت", "اجرا", "۲"),
        ("وضعیت", "اجرا", "1"),
    ]
    for kind, section, number in rows:
        await _statement(client, root, contract["id"], type=kind, section=section, statement_no=number)
    expected = [rows[4], rows[3], rows[2], rows[1], rows[0]]

    for query in ("", "&order_by=default&order=asc"):
        page = (await client.get(f"/api/v1/technical-office/statements?contract_id={contract['id']}{query}", headers=root)).json()
        assert [(s["type"], s["section"], s["statement_no"]) for s in page["items"]] == expected



@pytest.mark.asyncio
async def test_statement_import_without_section(client):
    """A file without «بخش» stores NULL; repeated numbers are told apart by amount."""
    ((root, _), _) = await make_super_admin_and_user(client)
    header = "نام پروژه,شماره قرارداد,نوع صورت‌وضعیت,شماره صورت‌وضعیت,دوره,مبلغ\n"
    contract = await _contract(client, root, contract_no="NS-1")
    await _statement(client, root, contract["id"], type="وضعیت", statement_no="1", amount="100")  # already stored as «اجرا»
    data = (header + "".join(f"پروژه,NS-1,وضعیت,1,1403/01/31,{amount}\n" for amount in (100, 200, 300))).encode("utf-8-sig")

    async def run():
        response = await client.post(
            "/api/v1/technical-office/import/statements?dry_run=false", headers=root,
            files={"file": ("s.csv", data, "text/csv")},
        )
        assert response.status_code == 200, response.text
        return response.json()

    first = await run()
    assert (first["new_count"], first["duplicate_count"], first["error_count"]) == (2, 1, 0)
    second = await run()
    assert (second["new_count"], second["duplicate_count"]) == (0, 3)

    url = f"/api/v1/technical-office/statements?contract_id={contract['id']}&section=بدون بخش"
    blank = (await client.get(url, headers=root)).json()["items"]
    assert sorted(float(item["amount"]) for item in blank) == [200, 300]
    assert all(item["section"] is None and item["period_from"] is None for item in blank)

    # Assigning a section afterwards works and leaves the other blank row alone.
    patched = await client.patch(f"/api/v1/technical-office/statements/{blank[0]['id']}", headers=root, json={"section": "مهندسی"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["section"] == "مهندسی"
