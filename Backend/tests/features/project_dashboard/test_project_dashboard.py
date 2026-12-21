"""Tests of the per-project revenue & cost dashboard.

The Rahkaran SQL Server is not available in tests: `execute_query` is monkeypatched with fixture rows (the
fixed T-SQL itself is checked structurally against the budget dashboard's shared definitions), and the access
rule is covered by an HTTP 403 for a user without the accounting grant.
"""

import uuid
from decimal import Decimal

import pytest

from app.core.security import create_access_token
from app.features.auth.models import User, UserRole
from app.features.budget_dashboard import service as budget_service
from app.features.budget_dashboard.models import BudgetPeriodInput
from app.features.db_connector.executor import QueryResult
from app.features.project_dashboard import service

_OVERVIEW_COLUMNS = ["code", "name", "fiscal_month", "revenue", "cost", "admin"]
B = 1e9


def _result(columns: list[str], rows: list[list]) -> QueryResult:
    return QueryResult(columns=columns, rows=rows, truncated=False, duration_ms=5)


# (code, name, fiscal_month, revenue, cost, admin) — Rial. 661070 is the head office: admin only.
_OVERVIEW_ROWS = [
    ["661279", "احداث راه A", 1, 100 * B, 80 * B, 0],
    ["661279", "احداث راه A", 2, 50 * B, 70 * B, 0],
    ["661285", "باند دوم B", 2, 40 * B, 60 * B, 0],
    ["661070", "دفتر مرکزی", 1, 0, 0, 30 * B],
    ["661156", "کارخانه اسفالت", 1, 0, 0, 0],
    [None, None, 1, 0, 5 * B, 1 * B],  # a cost line without any contract tafsili + admin
]


def _patch(monkeypatch, overview_rows=None):
    async def fake_execute(sql: str, max_rows: int | None = None):
        assert max_rows is not None and max_rows > 500  # the default 500-row cap would truncate a full year
        if "GROUP BY contract_dl_code, fiscal_month_no" in sql:
            return _result(_OVERVIEW_COLUMNS, overview_rows if overview_rows is not None else _OVERVIEW_ROWS)
        if "GROUP BY fiscal_month_no" in sql:  # one project, 12-month trend
            return _result(["fiscal_month", "name", "revenue", "cost"], [[1, "احداث راه A", 100 * B, 80 * B], [2, "احداث راه A", 50 * B, 70 * B], [12, "احداث راه A", 0, 10 * B]])
        if "GROUP BY fiscal_year" in sql:  # one project, history
            return _result(["fiscal_year", "name", "revenue", "cost"], [[1404, "احداث راه A", 150 * B, 160 * B], [1403, "احداث راه A", 20 * B, 0]])
        if "AS amount" in sql:  # cost by nature
            return _result(["title", "amount"], [["حقوق", 90 * B], ["نامعلوم", 30 * B], ["سایر", 10 * B], ["پیمانکاران", 30 * B]])
        return _result(["revenue", "cost"], [[190 * B, 215 * B]])  # company totals of the period

    monkeypatch.setattr("app.features.project_dashboard.service.execute_query", fake_execute)

    async def fake_freshness():
        return {"آخرین تاریخ سند": "2026-12-12"}

    monkeypatch.setattr("app.features.project_dashboard.service.data_freshness", fake_freshness)


async def _headers(db_session, role=UserRole.SUPER_ADMIN):
    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=role)
    db_session.add(user)
    await db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, role=user.role.value)}"}


@pytest.mark.asyncio
async def test_project_dashboard_forbidden_without_accounting_access(client, db_session):
    headers = await _headers(db_session, UserRole.USER)
    assert (await client.get("/api/v1/project-dashboard?fiscal_year=1404", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/project-dashboard/661279?fiscal_year=1404", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_overview_lists_projects_and_reconciles_with_the_budget_formulas(client, db_session, monkeypatch):
    _patch(monkeypatch)
    resp = await client.get("/api/v1/project-dashboard?fiscal_year=1404&from_month=1&to_month=2", headers=await _headers(db_session))
    assert resp.status_code == 200
    data = resp.json()

    # head office (admin only) and the all-zero cost centre are not projects
    assert [project["code"] for project in data["projects"]] == ["661279", "661285"]
    first = data["projects"][0]
    assert first["revenue"] == pytest.approx(150 * B) and first["cost"] == pytest.approx(150 * B)
    assert first["gross_profit"] == pytest.approx(0) and first["margin"] == pytest.approx(0)
    assert [month["fiscal_month"] for month in first["months"]] == [1, 2]
    assert data["projects"][1]["gross_profit"] == pytest.approx(-20 * B) and data["projects"][1]["margin"] == pytest.approx(-0.5)

    # lines without a contract tafsili are reported, never dropped
    unassigned = next(line for line in data["reconciliation"] if line["key"] == "unassigned")
    assert unassigned["cost"] == pytest.approx(5 * B) and unassigned["revenue"] == 0
    assert data["admin_expense"] == pytest.approx(31 * B)  # 30 (head office) + 1 (untagged), overhead stays out of the totals

    # totals = Σ projects + reconciliation, i.e. the budget dashboard's gross-profit definition (4110 − operating cost)
    totals = data["totals"]
    assert totals["revenue"] == pytest.approx(190 * B)
    assert totals["cost"] == pytest.approx(215 * B)
    assert totals["gross_profit"] == pytest.approx(totals["revenue"] - totals["cost"])
    assert totals["project_count"] == 2 and totals["loss_count"] == 1 and totals["profitable_count"] == 0
    assert first["revenue_share"] == pytest.approx(150 / 190)


@pytest.mark.asyncio
async def test_manual_unrecorded_amounts_are_added_like_in_the_budget_dashboard(client, db_session, monkeypatch):
    _patch(monkeypatch)
    db_session.add(BudgetPeriodInput(fiscal_year=1404, fiscal_month=1, unrecorded_operating_revenue=Decimal("10000000000"), unrecorded_operating_expense=Decimal("4000000000")))
    db_session.add(BudgetPeriodInput(fiscal_year=1404, fiscal_month=9, unrecorded_operating_revenue=Decimal("99000000000"), unrecorded_operating_expense=Decimal("0")))  # outside the range
    await db_session.commit()

    data = (await client.get("/api/v1/project-dashboard?fiscal_year=1404&from_month=1&to_month=2", headers=await _headers(db_session))).json()
    manual = next(line for line in data["reconciliation"] if line["key"] == "manual")
    assert manual["revenue"] == pytest.approx(10 * B) and manual["cost"] == pytest.approx(4 * B)
    assert data["totals"]["revenue"] == pytest.approx(200 * B)
    assert data["totals"]["cost"] == pytest.approx(219 * B)
    # a project's share is of the company total including the manual amounts
    assert data["projects"][0]["revenue_share"] == pytest.approx(150 / 200)


@pytest.mark.asyncio
async def test_overview_validation(client, db_session, monkeypatch):
    _patch(monkeypatch)
    headers = await _headers(db_session)
    assert (await client.get("/api/v1/project-dashboard?fiscal_year=1404&from_month=5&to_month=3", headers=headers)).status_code == 400
    assert (await client.get("/api/v1/project-dashboard?fiscal_year=1404&to_month=13", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/project-dashboard", headers=headers)).status_code == 422


@pytest.mark.asyncio
async def test_project_detail(client, db_session, monkeypatch):
    _patch(monkeypatch)
    resp = await client.get("/api/v1/project-dashboard/661279?fiscal_year=1404&from_month=1&to_month=2", headers=await _headers(db_session))
    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == "661279" and data["name"] == "احداث راه A"
    assert len(data["months"]) == 12  # whole fiscal year so the chart can show the context of the selected range
    assert data["period"]["revenue"] == pytest.approx(150 * B)  # months 1..2 only; month 12 is outside the range
    assert data["period"]["cost"] == pytest.approx(150 * B)
    assert data["revenue_share"] == pytest.approx(150 / 190)
    assert [year["fiscal_year"] for year in data["years"]] == [1403, 1404]
    assert data["lifetime"]["revenue"] == pytest.approx(170 * B) and data["lifetime"]["cost"] == pytest.approx(160 * B)
    # unknown detail categories and «سایر» fold into ONE misc row, exactly like the budget dashboard
    natures = {nature["key"]: nature for nature in data["natures"]}
    assert natures["payroll"]["amount"] == pytest.approx(90 * B)
    assert natures["misc"]["amount"] == pytest.approx(40 * B)
    assert natures["payroll"]["share"] == pytest.approx(90 / 150)  # of the project's operating cost in the period
    assert data["natures"][0]["key"] == "payroll"  # sorted by amount


@pytest.mark.asyncio
async def test_project_detail_validation_and_missing_project(client, db_session, monkeypatch):
    _patch(monkeypatch)
    headers = await _headers(db_session)
    assert (await client.get("/api/v1/project-dashboard/12?fiscal_year=1404", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/project-dashboard/771279?fiscal_year=1404", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/project-dashboard/66127x?fiscal_year=1404", headers=headers)).status_code == 422

    async def empty(sql: str, max_rows: int | None = None):
        return _result(["fiscal_year", "name", "revenue", "cost"], [])

    monkeypatch.setattr("app.features.project_dashboard.service.execute_query", empty)
    assert (await client.get("/api/v1/project-dashboard/661279?fiscal_year=1404", headers=headers)).status_code == 404


def test_sql_uses_the_budget_dashboard_definitions():
    """The project figures must come from the very same filter and GL codes as the company figures."""
    overview = service._overview_sql(1404, 1, 12)
    assert budget_service._BASE_FILTER in overview
    assert budget_service._period_filter(1404, 1, 12) in overview
    for code in ("4110", "1117", "5111", "5112", "6113", "6112", "6213"):
        assert f"'{code}'" in overview
    assert "6211" not in overview and "4113" not in overview and "4114" not in overview
    assert "contract_dl_code" in overview
    detail = service._natures_sql("661279", 1404, 1, 12)
    assert budget_service._LEVEL6_NATURE_CASE in detail and "contract_dl_code = '661279'" in detail


# ------------------------------------------------------------------------------------------ documents (drill-down)

_DOC_COLUMNS = ["voucher_id", "voucher_number", "jalali_date", "voucher_state", "voucher_type", "created_by", "gl4", "sl_code", "sl_title",
                "detail_category", "counterparty_name", "equipment_name", "expense_item_name", "line_description", "voucher_description", "amount", "kind"]


def _patch_documents(monkeypatch, seen: list):
    async def fake_execute(sql: str, max_rows: int | None = None):
        seen.append(sql)
        if "COUNT_BIG" in sql:
            return _result(["total_count", "revenue", "cost"], [[3, 100 * B, 40 * B]])
        return _result(_DOC_COLUMNS, [
            [11, "253", "1405/09/18", "موقت", "عمومی", "میلاد", "1117", "111704", "حقوق", "حقوق", None, None, None, "حقوق آذر", "", 30 * B, "cost"],
            [10, "221", "1405/08/30", "قطعی", "عمومی", "مرتضی", "4110", "411010", "درآمد پیمان", None, "شهرداری", None, None, None, "بابت صورت وضعیت 7", 100 * B, "revenue"],
        ])

    monkeypatch.setattr("app.features.project_dashboard.service.execute_query", fake_execute)


def test_documents_sql_uses_the_dashboard_definition_and_hides_the_year_end_transfer():
    where = service._documents_where("661279", 1404, 2, 5, "all", "")
    assert budget_service._BASE_FILTER in where and budget_service._period_filter(1404, 2, 5) in where
    assert "contract_dl_code = '661279'" in where and "is_wip_transfer = 0" in where
    for code in ("4110", "1117", "5111", "5112", "6113", "6112"):
        assert f"'{code}'" in where
    assert "'4110'" not in service._documents_where("661279", 1404, 1, 12, "cost", "")
    assert "'1117'" not in service._documents_where("661279", 1404, 1, 12, "revenue", "")
    page = service._documents_page_sql(where, "date", 100, 50)
    assert "ORDER BY voucher_date DESC" in page and "OFFSET 100 ROWS FETCH NEXT 50 ROWS ONLY" in page
    assert "ABS(" in service._documents_page_sql(where, "amount", 0, 10)


@pytest.mark.parametrize("hostile", ["x' OR 1=1 --", "a'; DROP TABLE ai.ledger_lines;--", "100%", "[a]", "a_b", "N'x'", "\\", "' + (SELECT 1) + '"])
def test_documents_search_never_puts_unsafe_text_into_sql(hostile):
    """Words such as DROP or -- may appear, but only INSIDE a quoted LIKE literal made of word characters: no quote, `;`, bracket
    (other than our own yeh/kaf classes), `%` or `_` can come from the user, so the statement can never be closed early."""
    import re

    conditions = " ".join(service._search_conditions(hostile))
    literals = re.findall(r"LIKE N'(.*?)'", conditions)
    for literal in literals:
        assert literal.startswith("%") and literal.endswith("%")
        assert re.fullmatch(r"[\w\-/.\[\]]*", literal[1:-1])
        assert "_" not in literal and ";" not in literal and "'" not in literal and "%" not in literal[1:-1]
    # every quote in the text is one of ours: N'' (the ISNULL fallback), the LIKE literals or the voucher-number literal
    leftover = re.sub(r"N''|LIKE N'.*?'|= N'\d+'", "", conditions)
    assert "'" not in leftover


def test_documents_search_matches_persian_and_arabic_letters_and_voucher_numbers():
    sql = " ".join(service._search_conditions("کیمیا 253"))
    assert "[کك]" in sql and "[یي]" in sql and "CAST(voucher_number AS NVARCHAR(30)) = N'253'" in sql
    assert len(service._search_conditions("a b c d e f g h")) == 5  # at most five words


@pytest.mark.asyncio
async def test_project_documents_endpoint(client, db_session, monkeypatch):
    seen: list[str] = []
    _patch_documents(monkeypatch, seen)
    headers = await _headers(db_session)
    resp = await client.get("/api/v1/project-dashboard/661279/documents?fiscal_year=1405&from_month=1&to_month=3&q=حقوق&limit=2", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 3 and data["has_more"] is True and len(data["items"]) == 2
    assert data["total_revenue"] == pytest.approx(100 * B) and data["total_cost"] == pytest.approx(40 * B)
    first, second = data["items"]
    assert first["kind"] == "cost" and first["amount"] == pytest.approx(30 * B) and first["description"] == "حقوق آذر" and first["created_by"] == "میلاد"
    assert second["kind"] == "revenue" and second["counterparty"] == "شهرداری" and second["description"] == "بابت صورت وضعیت 7"  # voucher description fallback
    assert all("contract_dl_code = '661279'" in sql for sql in seen) and any("حقوق" in sql for sql in seen)


@pytest.mark.asyncio
async def test_project_documents_validation_and_access(client, db_session, monkeypatch):
    _patch_documents(monkeypatch, [])
    headers = await _headers(db_session)
    base = "/api/v1/project-dashboard/661279/documents?fiscal_year=1405"
    assert (await client.get(base + "&kind=bogus", headers=headers)).status_code == 422
    assert (await client.get(base + "&sort=bogus", headers=headers)).status_code == 422
    assert (await client.get(base + "&limit=1000", headers=headers)).status_code == 422
    assert (await client.get(base + "&from_month=5&to_month=2", headers=headers)).status_code == 400
    assert (await client.get("/api/v1/project-dashboard/12/documents?fiscal_year=1405", headers=headers)).status_code == 422
    plain = await _headers(db_session, role=UserRole.USER)
    assert (await client.get(base, headers=plain)).status_code == 403
