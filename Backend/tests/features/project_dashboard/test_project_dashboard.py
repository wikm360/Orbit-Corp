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
