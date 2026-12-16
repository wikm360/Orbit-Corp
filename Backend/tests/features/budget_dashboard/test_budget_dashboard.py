"""Tests of the budget-dashboard endpoints.

The Rahkaran SQL Server is not available in tests: the fixed aggregates are covered by
monkeypatching `execute_query` with fixture rows, and the access rule is covered by an
HTTP 403 for a user without the accounting grant.
"""

import io
import uuid

import openpyxl
import pytest

from app.core.security import create_access_token
from app.features.auth.models import User, UserRole
from app.features.budget_dashboard.parser import ParsedBudget, _find_approval_date, _find_budget_fiscal_year
from app.features.db_connector.executor import QueryResult


def _pnl_row(side: str) -> list:
    """One side of the P&L aggregate (values in Rial, ~11,650 / 919 / 10,730 milliard)."""
    scale = {"current": 1e12, "previous": 0.9e12}[side]
    return [
        side,
        11.65 * scale,  # revenue_total
        10.73 * scale,  # revenue_operating
        0.92 * scale,  # revenue_non_operating
        11.05 * scale,  # expense_operating
        0.06 * scale,  # expense_non_operating
        10.68 * scale,  # revenue_contract
        0.05 * scale,  # revenue_other_operating
        0.73 * scale,  # revenue_asset_sales
        0.19 * scale,  # revenue_other
        3.82 * scale,  # expense_payroll
        0.83 * scale,  # expense_depreciation
        1.33 * scale,  # expense_subcontract
        0.06 * scale,  # expense_financial
    ]


_PNL_COLUMNS = [
    "side", "revenue_total", "revenue_operating", "revenue_non_operating",
    "expense_operating", "expense_non_operating", "revenue_contract", "revenue_other_operating",
    "revenue_asset_sales", "revenue_other", "expense_payroll", "expense_depreciation",
    "expense_subcontract", "expense_financial",
]

_BALANCES_COLUMNS = ["side", "bank", "ar_trade", "ar_other", "ar_party", "payables"]

_NATURES_COLUMNS = ["title", "cur_amount", "prev_amount"]


def _query_result(columns: list[str], rows: list[list]) -> QueryResult:
    return QueryResult(columns=columns, rows=rows, truncated=False, duration_ms=12)


async def _patch_executor(monkeypatch, headcounts=(547.0, 530.0)):
    """Patches execute_query so each of the fixed dashboard statements gets a fixture result."""
    async def fake_execute(sql: str, max_rows: int | None = None):
        if "GROUP BY side" in sql and "revenue_total" in sql:
            return _query_result(_PNL_COLUMNS, [_pnl_row("current"), _pnl_row("previous")])
        if "GROUP BY side" in sql:  # balances
            return _query_result(
                _BALANCES_COLUMNS,
                [["current", 742e9, 12.1e12, 2.8e12, 9.6e12, 12.3e12], ["previous", 700e9, 10e12, 2e12, 8e12, 10e12]],
            )
        if "avg_headcount" in sql:
            # FY1404 current range starts at 140407; anything else in the test is the prior period.
            value = headcounts[0] if "140407" in sql else headcounts[1]
            return _query_result(["avg_headcount"], [[value]])
        if "fiscal_years" in sql:
            return _query_result(
                ["fiscal_year", "start_jalali", "end_jalali", "closing_state", "voucher_count"],
                [[1404, "1404/07/01", "1405/06/31", "جاری (باز)", 9570], [1403, "1403/07/01", "1404/06/31", "بسته‌شده", 8900]],
            )
        # expense natures
        return _query_result(
            _NATURES_COLUMNS,
            [["حقوق", 3.82e12, 2.6e12], ["پیمانکاران", 1.33e12, 1.6e12], ["سایر", 0.05e12, 0.04e12]],
        )

    monkeypatch.setattr("app.features.budget_dashboard.service.execute_query", fake_execute)


@pytest.mark.asyncio
async def test_budget_dashboard_forbidden_without_accounting_access(client, db_session):
    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.USER)
    db_session.add(user)
    await db_session.commit()

    token = create_access_token(user_id=user.id, role=user.role.value)
    resp = await client.get("/api/v1/budget-dashboard?fiscal_year=1404", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403

    years = await client.get("/api/v1/budget-dashboard/fiscal-years", headers={"Authorization": f"Bearer {token}"})
    assert years.status_code == 403


@pytest.mark.asyncio
async def test_budget_dashboard_metrics_and_validation(client, db_session, monkeypatch):
    await _patch_executor(monkeypatch)
    super_admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(super_admin)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=super_admin.id, role=super_admin.role.value)}"}

    resp = await client.get("/api/v1/budget-dashboard?fiscal_year=1404&to_month=11", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["fiscal_year"] == 1404 and data["to_month"] == 11
    assert data["period_label"].startswith("مهر 1404") and "مرداد 1405" in data["period_label"]
    assert "1403" in data["comparison_label"]

    current = data["current"]
    assert current["revenue_total"] == pytest.approx(current["revenue_operating"] + current["revenue_non_operating"], abs=1.0)
    assert current["profit_before_tax"] == pytest.approx(current["revenue_total"] - current["expense_total"], abs=1.0)
    assert current["operating_profit"] == pytest.approx(current["revenue_operating"] - current["expense_operating"], abs=1.0)
    assert data["previous"]["revenue_total"] == pytest.approx(11.65 * 0.9e12, rel=0.01)

    # Ratios: profit margin = profit / revenue
    assert data["ratios_current"]["profit_margin"] == pytest.approx(
        current["profit_before_tax"] / current["revenue_total"], abs=1e-6
    )
    assert data["ratios_current"]["payroll_to_operating_revenue"] == pytest.approx(
        current["expense_payroll"] / current["revenue_operating"], abs=1e-6
    )
    # Balances and comparison series
    assert data["balances_current"]["bank"] == pytest.approx(742e9, rel=0.001)
    assert len(data["expense_natures"]) == 3
    assert data["expense_natures"][0]["title"] == "حقوق و دستمزد"
    assert data["average_headcount_current"] == 547.0

    # Month-range validation
    bad = await client.get("/api/v1/budget-dashboard?fiscal_year=1404&to_month=13", headers=headers)
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_fiscal_years_endpoint(client, db_session, monkeypatch):
    await _patch_executor(monkeypatch)
    super_admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(super_admin)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=super_admin.id, role=super_admin.role.value)}"}

    resp = await client.get("/api/v1/budget-dashboard/fiscal-years", headers=headers)
    assert resp.status_code == 200
    years = resp.json()
    assert years[0]["fiscal_year"] == 1404
    assert years[0]["closing_state"].startswith("جاری")


def _extraction_workbook(approval_sentence: str, forecast_header: str, prior_budget_header: str = "بودجه مصوب سال مالی منتهی به 1405/06/31") -> openpyxl.Workbook:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in ("7", "8", "9", "15", "16", "17", "18-19", "20", "25", "26", "27"):
        wb.create_sheet(name)
    cover = wb.create_sheet("1")
    cover["A19"] = approval_sentence
    pnl = wb["7"]
    pnl["C5"] = forecast_header
    pnl["E5"] = prior_budget_header  # prior-year budget header, must lose to the newest forecast
    return wb


def test_parser_extracts_approval_date_and_fiscal_year():
    wb = _extraction_workbook(
        "این بودجه طبق استانداردهای حسابداری تهیه و در تاريخ ۱۴۰۵/۶/۳۱ به تصویب هيات مديره شرکت رسيده است .",
        "پیش بینی سال مالی منتهی به 1406/06/31",
    )
    assert _find_approval_date(wb) == "1405/06/31"
    # The newest Shahrivar-ending header is the forecast; the prior-year budget (1405/06/31 → 1404) loses.
    assert _find_budget_fiscal_year(wb) == 1405


def test_parser_returns_none_without_markers():
    wb = _extraction_workbook("بدون جمله تصویب", "سرصفحه بدون تاریخ", prior_budget_header="")
    assert _find_approval_date(wb) is None
    assert _find_budget_fiscal_year(wb) is None


def _fake_parsed(approval_date: str | None, fiscal_year: int | None) -> ParsedBudget:
    return ParsedBudget(
        annual_metrics={"revenue_operating": 50_500_000.0},
        lines=[{"category_key": "materials", "title": "مواد و مصالح", "annual_amount": 1_000.0, "source_sheet": "16", "source_row": 32}],
        validation={"unit": "million_rial", "checks": {}},
        approval_date=approval_date,
        budget_fiscal_year=fiscal_year,
    )


@pytest.mark.asyncio
async def test_budget_import_rejects_wrong_fiscal_year(client, db_session, monkeypatch):
    monkeypatch.setattr(
        "app.features.budget_dashboard.service.parse_budget_workbook",
        lambda data: _fake_parsed("1405/06/31", 1405),
    )
    super_admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(super_admin)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=super_admin.id, role=super_admin.role.value)}"}

    resp = await client.post(
        "/api/v1/budget-dashboard/budgets/import?fiscal_year=1404",
        headers=headers,
        files={"file": ("budget.xlsx", b"whatever", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 400
    assert "1405" in resp.json()["detail"] and "1404" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_budget_import_uses_workbook_approval_date_and_delete(client, db_session, monkeypatch):
    monkeypatch.setattr(
        "app.features.budget_dashboard.service.parse_budget_workbook",
        lambda data: _fake_parsed("1405/06/31", 1405),
    )
    super_admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(super_admin)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=super_admin.id, role=super_admin.role.value)}"}

    resp = await client.post(
        "/api/v1/budget-dashboard/budgets/import?fiscal_year=1405",
        headers=headers,
        files={"file": ("Budget_CompanyName_1405_1406.xlsx", b"whatever", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 201
    created = resp.json()
    # تاریخ تصویب از خود فایل خوانده شد، نه از ورودی کاربر
    assert created["approval_date"] == "1405/06/31"
    assert created["status"] == "draft"

    # workbook without the approval sentence → explicit error (the param stays as a fallback)
    monkeypatch.setattr(
        "app.features.budget_dashboard.service.parse_budget_workbook",
        lambda data: _fake_parsed(None, 1405),
    )
    missing = await client.post(
        "/api/v1/budget-dashboard/budgets/import?fiscal_year=1405",
        headers=headers,
        files={"file": ("no-date.xlsx", b"whatever", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert missing.status_code == 400
    assert "تاریخ تصویب" in missing.json()["detail"]

    deleted = await client.delete(f"/api/v1/budget-dashboard/budgets/{created['id']}", headers=headers)
    assert deleted.status_code == 204
    listed = await client.get("/api/v1/budget-dashboard/budgets?fiscal_year=1405", headers=headers)
    assert listed.status_code == 200 and listed.json() == []
    again = await client.delete(f"/api/v1/budget-dashboard/budgets/{created['id']}", headers=headers)
    assert again.status_code == 404
