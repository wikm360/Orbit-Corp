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
from app.core.exceptions import BadRequestError
from app.features.budget_dashboard.models import BudgetLine, BudgetVersion
from app.features.budget_dashboard.parser import ParsedBudget, _find_approval_date, _find_budget_fiscal_year, parse_budget_workbook
from app.features.budget_dashboard.service import _map_natures
from app.features.db_connector.executor import QueryResult


_PNL_COLUMNS = [
    "revenue_operating", "revenue_other_operating", "revenue_non_operating", "revenue_asset_sales",
    "expense_operating", "expense_admin", "expense_other_operating", "expense_financial",
    "expense_payroll", "expense_depreciation", "expense_subcontract",
]


def _pnl_row() -> list:
    """The P&L aggregate by GL code (values in Rial): 4110 / 4113 / 4114 / asset sales, 1117+5111+5112+6113+6112 / 6213 / 5110 / 6211."""
    t = 1e12
    return [10.68 * t, 0.05 * t, 0.92 * t, 0.73 * t, 9.50 * t, 0.40 * t, 0.27 * t, 0.06 * t, 3.82 * t, 0.83 * t, 1.33 * t]


_FY1404_YMS = [140407, 140408, 140409, 140410, 140411, 140412, 140501, 140502, 140503, 140504, 140505, 140506]
_BALANCES_COLUMNS = ["bank", "ar_trade", "ar_other", "ar_party", "payables"]

_NATURES_COLUMNS = ["title", "cur_amount"]


def _query_result(columns: list[str], rows: list[list]) -> QueryResult:
    return QueryResult(columns=columns, rows=rows, truncated=False, duration_ms=12)


async def _patch_executor(monkeypatch, headcount=547.0):
    """Patches execute_query so each of the fixed dashboard statements gets a fixture result."""
    async def fake_execute(sql: str, max_rows: int | None = None):
        assert "1403" not in sql and "140307" not in sql  # no prior-year (1403) data is requested any more
        if "AS excluded_net_debit" in sql:  # accounts outside the finance formula (5114 …)
            return _query_result(["excluded_code", "excluded_title", "excluded_net_debit"], [["5114", "حساب بیرون از فرمول", 0.05e12]])
        if "AS expense_admin" in sql:
            return _query_result(_PNL_COLUMNS, [_pnl_row()])
        if "AS ar_trade" in sql:  # balances
            return _query_result(_BALANCES_COLUMNS, [[742e9, 12.1e12, 2.8e12, 9.6e12, 12.3e12]])
        if "payroll_headcount" in sql:  # employees paid per Jalali year-month, for the whole fiscal year 1404
            return _query_result(["issue_year_month", "payroll_headcount"], [[ym, headcount] for ym in _FY1404_YMS])
        if "fiscal_years" in sql:
            return _query_result(
                ["fiscal_year", "start_jalali", "end_jalali", "closing_state", "voucher_count"],
                [[1404, "1404/07/01", "1405/06/31", "جاری (باز)", 9570], [1403, "1403/07/01", "1404/06/31", "بسته‌شده", 8900]],
            )
        # expense natures
        return _query_result(
            _NATURES_COLUMNS,
            [["حقوق", 3.82e12], ["پیمانکاران", 1.33e12], ["سایر", 0.05e12]],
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
    assert "previous" not in data and "comparison_label" not in data and "balances_previous" not in data

    current = data["current"]
    # finance chain: 4110 − (1117+5111+5112+6113+6112) = gross; − 6213 + 4113 − 5110 = operating; − 6211 + 4114 = before tax
    assert current["gross_profit"] == pytest.approx(current["revenue_operating"] - current["expense_operating"], abs=1.0)
    assert current["operating_profit"] == pytest.approx(current["gross_profit"] - current["expense_admin"] + current["revenue_other_operating"] - current["expense_other_operating"], abs=1.0)
    assert current["expense_other_operating"] == pytest.approx(0.27e12)  # 5110
    assert current["profit_before_tax"] == pytest.approx(current["operating_profit"] - current["expense_financial"] + current["revenue_non_operating"], abs=1.0)
    assert current["revenue_operating"] == pytest.approx(10.68e12)  # 4110 only, no 4113 mixed in
    assert [item["code"] for item in data["excluded_accounts"]] == ["5114"]  # reported, not in any total
    assert current["expense_total"] == pytest.approx(current["expense_operating"] + current["expense_admin"] + current["expense_other_operating"] + current["expense_financial"], abs=1.0)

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


@pytest.mark.asyncio
async def test_budget_follows_finance_rule_schedule_revenue_and_factor_for_the_rest(client, db_session, monkeypatch):
    """Finance rule: factor = 4110 of the period ÷ annual «درآمد عملیاتی»; operating revenue budget = the monthly plan
    (sheet 9) of the SELECTED months; every other item (profits included) = annual × factor."""
    await _patch_executor(monkeypatch)
    super_admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(super_admin)
    plan = [3_890_000.0, 5_542_000.0, 5_222_000.0, 4_622_000.0, 5_222_000.0, 4_082_000.0] + [3_540_000.0] * 5 + [3_735_000.0]
    annual = {
        "revenue_operating": 50_000_000.0, "revenue_other_operating": 500_000.0, "revenue_non_operating": 1_713_470.0,
        "expense_operating": 39_946_808.0, "expense_admin": 506_606.0, "expense_financial": 4_000_000.0,
        "expense_payroll": 9_679_357.0, "profit_before_tax": 7_760_056.0, "gross_profit": 10_053_192.0,
        "monthly_revenue_plan": plan, "expense_operating_monthly_sum": 246_893_602.0,
    }
    db_session.add(BudgetVersion(
        fiscal_year=1404, version_number=1, status="approved", approval_date="1404/06/20",
        source_filename="b.xlsx", source_sha256="a" * 64, source_file=b"x", unit="million_rial",
        annual_metrics=annual, validation={},
        lines=[
            BudgetLine(category_key="wages", title="ناریه", annual_amount=113_401.6, source_sheet="18-19", source_row=32),
            BudgetLine(category_key="payroll", title="حقوق و دستمزد", annual_amount=9_679_357.0, source_sheet="17", source_row=32),
        ],
    ))
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=super_admin.id, role=super_admin.role.value)}"}

    data = (await client.get("/api/v1/budget-dashboard?fiscal_year=1404&from_month=2&to_month=4", headers=headers)).json()
    factor = 10.68e12 / (50_000_000 * 1e6)  # 4110 only ÷ the annual operating-revenue line (not 50.5M)
    assert data["budget_factor"] == pytest.approx(factor)
    assert data["budget_revenue_source"] == "schedule"
    # revenue budget = months 2..4 of the plan (آبان+آذر+دی), NOT annual × factor
    assert data["budget"]["revenue_operating"] == pytest.approx((5_542_000 + 5_222_000 + 4_622_000) * 1e6)
    # operating cost: sum of the monthly columns × factor, not the annual cost
    assert data["budget"]["expense_operating"] == pytest.approx(246_893_602 * 1e6 * factor)
    # everything else: annual × factor — including the profit lines
    assert data["budget"]["gross_profit"] == pytest.approx(10_053_192 * 1e6 * factor, rel=1e-6)
    assert data["budget"]["profit_before_tax"] == pytest.approx(7_760_056 * 1e6 * factor, rel=1e-6)
    # ratios use the consistent annual proportions (not the scheduled revenue)
    assert data["budget_ratios"]["payroll_to_operating_revenue"] == pytest.approx(9_679_357 / 50_000_000, rel=1e-6)
    by_key = {item["key"]: item for item in data["expense_natures"]}
    assert by_key["payroll"]["budget"] == pytest.approx(9_679_357 * 1e6 * factor)
    # budgeted nature without postings in the period is still listed (actual 0)
    assert by_key["wages"]["current"] == 0 and by_key["wages"]["budget"] == pytest.approx(113_401.6 * 1e6 * factor)


def test_unknown_nature_buckets_share_a_single_misc_budget():
    lines = [BudgetLine(category_key="misc", title="سایر هزینه‌ها", annual_amount=1_000.0, source_sheet="7", source_row=None)]
    rows = [
        {"title": "سایر", "cur_amount": 10.0},
        {"title": "دسته‌ی ناشناخته‌ی یک", "cur_amount": 5.0},
        {"title": "دسته‌ی ناشناخته‌ی دو", "cur_amount": 1.0},
    ]
    natures = _map_natures(rows, lines, 0.5)
    assert [n.key for n in natures] == ["misc"]
    assert natures[0].current == 16.0
    assert natures[0].budget == pytest.approx(1_000.0 * 1_000_000 * 0.5)  # counted once, not per bucket


def test_parser_rejects_workbook_without_calculated_revenue():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in ("7", "8", "9", "15", "16", "17", "18-19", "20", "25", "26", "27", "Budget"):
        wb.create_sheet(name)
    wb["7"]["A1"] = "درآمد های عملیاتی"  # label present, forecast cell never calculated
    buffer = io.BytesIO()
    wb.save(buffer)
    with pytest.raises(BadRequestError, match="صفر یا خالی"):
        parse_budget_workbook(buffer.getvalue())


def test_zero_operating_revenue_period_has_no_adjusted_budget():
    """No revenue yet (e.g. a freshly started fiscal year) must not yield an all-zero budget to compare costs with."""
    import asyncio
    from app.features.budget_dashboard import service

    class _Res:
        def __init__(self, value): self.value = value
        def scalar_one_or_none(self): return self.value
        def scalars(self): return self
        def all(self): return []

    class _Db:
        def __init__(self, version): self.version = version
        async def execute(self, _): return _Res(self.version)

    version = BudgetVersion(
        id=uuid.uuid4(), fiscal_year=1405, version_number=1, status="approved", approval_date="1405/06/31",
        source_filename="b.xlsx", source_sha256="b" * 64, source_file=b"x", unit="million_rial",
        annual_metrics={"revenue_operating": 50_000_000.0, "expense_admin": 506_606.0, "expense_operating_monthly_sum": 246_893_602.0}, validation={},
        lines=[BudgetLine(category_key="payroll", title="حقوق و دستمزد", annual_amount=9_679_357.0, source_sheet="17", source_row=32)],
        uploaded_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    )

    async def run():
        async def fake_execute(sql, max_rows=None):
            if "AS excluded_net_debit" in sql:
                return _query_result(["excluded_code", "excluded_title", "excluded_net_debit"], [])
            if "AS expense_admin" in sql:
                row = [0.0] * len(_PNL_COLUMNS)
                row[_PNL_COLUMNS.index("expense_operating")] = 360e9
                return _query_result(_PNL_COLUMNS, [row])
            if "AS ar_trade" in sql:
                return _query_result(_BALANCES_COLUMNS, [[0, 0, 0, 0, 0]])
            if "payroll_headcount" in sql:
                return _query_result(["issue_year_month", "payroll_headcount"], [])
            return _query_result(_NATURES_COLUMNS, [["حقوق", 360e9]])
        service.execute_query = fake_execute
        async def fake_freshness(): return {}
        service.data_freshness = fake_freshness
        return await service.build_dashboard(fiscal_year=1405, from_month=1, to_month=3, db=_Db(version))

    original = (service.execute_query, service.data_freshness)
    try:
        data = asyncio.run(run())
    finally:
        service.execute_query, service.data_freshness = original
    assert data.budget_factor is None and data.budget is None
    assert all(item.budget is None for item in data.expense_natures)
    assert "درآمد عملیاتی ثبت نشده" in data.budget_note


def test_monthly_revenue_plan_of_the_sample_workbook_is_cumulative_with_carried_blanks():
    """Sheet 9 holds a CUMULATIVE curve per project (blank = finished, carry the last value): the monthly plan is the
    difference of the cumulative totals and its 12 months add up to the annual 50,000,000 (million rial)."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "eval" / "Budget_CompanyName_1405_1406 v4.xlsx"
    if not path.exists():
        pytest.skip("sample workbook not available")
    parsed = parse_budget_workbook(path.read_bytes())
    plan = parsed.annual_metrics["monthly_revenue_plan"]
    assert len(plan) == 12
    assert sum(plan) == pytest.approx(50_000_000.0)
    assert plan[0] == pytest.approx(3_890_000.0)  # مهر
    assert all(month >= 0 for month in plan)
    assert parsed.annual_metrics["expense_operating_monthly_sum"] == pytest.approx(246_893_602.1, abs=1.0)
    # the budget's chain reproduces the workbook's own P&L
    metrics = parsed.annual_metrics
    assert metrics["gross_profit"] == pytest.approx(metrics["revenue_operating"] - metrics["expense_operating"])
    assert metrics["operating_profit"] == pytest.approx(metrics["gross_profit"] - metrics["expense_admin"] + metrics["revenue_other_operating"] - metrics["expense_other_operating"], abs=1.0)
    assert metrics["profit_before_tax"] == pytest.approx(7_760_056.0, abs=1.0)


def test_version_stored_by_the_old_parser_asks_for_a_reimport():
    import asyncio
    import datetime
    from app.features.budget_dashboard import service

    class _Res:
        def __init__(self, value): self.value = value
        def scalar_one_or_none(self): return self.value
        def scalars(self): return self
        def all(self): return []

    class _Db:
        def __init__(self, version): self.version = version
        async def execute(self, _): return _Res(self.version)

    old = BudgetVersion(
        id=uuid.uuid4(), fiscal_year=1405, version_number=1, status="approved", approval_date="1405/06/31",
        source_filename="b.xlsx", source_sha256="c" * 64, source_file=b"x", unit="million_rial",
        annual_metrics={"revenue_operating": 50_500_000.0, "expense_total": 44_453_414.0}, validation={}, lines=[],
        uploaded_at=datetime.datetime.now(datetime.timezone.utc),
    )

    async def run():
        async def fake_execute(sql, max_rows=None):
            if "AS excluded_net_debit" in sql:
                return _query_result(["excluded_code", "excluded_title", "excluded_net_debit"], [])
            if "AS expense_admin" in sql:
                return _query_result(_PNL_COLUMNS, [_pnl_row()])
            if "AS ar_trade" in sql:
                return _query_result(_BALANCES_COLUMNS, [[0, 0, 0, 0, 0]])
            if "payroll_headcount" in sql:
                return _query_result(["issue_year_month", "payroll_headcount"], [])
            return _query_result(_NATURES_COLUMNS, [])
        async def fake_freshness(): return {}
        service.execute_query, service.data_freshness = fake_execute, fake_freshness
        return await service.build_dashboard(fiscal_year=1405, from_month=1, to_month=12, db=_Db(old))

    original = (service.execute_query, service.data_freshness)
    try:
        data = asyncio.run(run())
    finally:
        service.execute_query, service.data_freshness = original
    assert data.budget is None and data.budget_factor is None
    assert "دوباره بارگذاری" in data.budget_note


async def _admin_headers(db_session) -> dict:
    admin = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.SUPER_ADMIN)
    db_session.add(admin)
    await db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(user_id=admin.id, role=admin.role.value)}"}


@pytest.mark.asyncio
async def test_period_inputs_need_the_budget_management_permission(client, db_session):
    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.USER, accounting_access=True)
    db_session.add(user)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(user_id=user.id, role=user.role.value)}"}
    assert (await client.get("/api/v1/budget-dashboard/period-inputs?fiscal_year=1405", headers=headers)).status_code == 403
    assert (await client.put("/api/v1/budget-dashboard/period-inputs?fiscal_year=1405", headers=headers, json=[])).status_code == 403


@pytest.mark.asyncio
async def test_period_inputs_roundtrip_validation_and_empty_month_removal(client, db_session):
    headers = await _admin_headers(db_session)
    url = "/api/v1/budget-dashboard/period-inputs?fiscal_year=1405"
    listed = (await client.get(url, headers=headers)).json()
    assert [row["fiscal_month"] for row in listed] == list(range(1, 13)) and all(row["headcount"] is None for row in listed)

    saved = (await client.put(url, headers=headers, json=[
        {"fiscal_month": 3, "headcount": 520, "unrecorded_operating_revenue": 2.5e9, "unrecorded_operating_expense": 1e9},
        {"fiscal_month": 4, "headcount": None, "unrecorded_operating_revenue": 0, "unrecorded_operating_expense": 0},
    ])).json()
    assert saved[2] == {"fiscal_month": 3, "headcount": 520, "unrecorded_operating_revenue": 2.5e9, "unrecorded_operating_expense": 1e9}
    assert saved[3]["headcount"] is None  # an empty month is not stored

    # clearing a month removes it
    cleared = (await client.put(url, headers=headers, json=[{"fiscal_month": 3}])).json()
    assert cleared[2]["headcount"] is None and cleared[2]["unrecorded_operating_revenue"] == 0

    # validation: duplicated month, month out of range, negative amount
    assert (await client.put(url, headers=headers, json=[{"fiscal_month": 1}, {"fiscal_month": 1}])).status_code == 400
    assert (await client.put(url, headers=headers, json=[{"fiscal_month": 13}])).status_code == 422
    assert (await client.put(url, headers=headers, json=[{"fiscal_month": 2, "unrecorded_operating_revenue": -1}])).status_code == 422


@pytest.mark.asyncio
async def test_manual_inputs_feed_operating_revenue_cost_headcount_and_natures(client, db_session, monkeypatch):
    await _patch_executor(monkeypatch, headcount=547.0)
    headers = await _admin_headers(db_session)
    base = (await client.get("/api/v1/budget-dashboard?fiscal_year=1404&from_month=1&to_month=3", headers=headers)).json()
    assert base["manual_inputs"] == {"unrecorded_operating_revenue": 0, "unrecorded_operating_expense": 0, "manual_headcount_months": 0}
    assert base["average_headcount_current"] == 547.0

    await client.put("/api/v1/budget-dashboard/period-inputs?fiscal_year=1404", headers=headers, json=[
        {"fiscal_month": 1, "headcount": 600, "unrecorded_operating_revenue": 3e9, "unrecorded_operating_expense": 1e9},
        {"fiscal_month": 3, "unrecorded_operating_revenue": 2e9, "unrecorded_operating_expense": 0.5e9},
        {"fiscal_month": 9, "headcount": 999, "unrecorded_operating_revenue": 9e12},  # outside the selected range
    ])
    data = (await client.get("/api/v1/budget-dashboard?fiscal_year=1404&from_month=1&to_month=3", headers=headers)).json()
    before, after = base["current"], data["current"]
    # unrecorded revenue (3+2 milliard) joins operating revenue, unrecorded cost (1+0.5) joins operating cost
    assert after["revenue_operating"] == pytest.approx(before["revenue_operating"] + 5e9)
    assert after["expense_operating"] == pytest.approx(before["expense_operating"] + 1.5e9)
    # everything derived follows: gross, operating and pre-tax profit; the out-of-range month changes nothing
    assert after["gross_profit"] == pytest.approx(before["gross_profit"] + 3.5e9)
    assert after["profit_before_tax"] == pytest.approx(before["profit_before_tax"] + 3.5e9)
    assert data["manual_inputs"] == {"unrecorded_operating_revenue": 5e9, "unrecorded_operating_expense": 1.5e9, "manual_headcount_months": 1}
    # headcount: month 1 replaced by 600, months 2–3 stay the database's 547 → average of three months
    assert data["average_headcount_current"] == pytest.approx((600 + 547 + 547) / 3)
    # the manual cost has its own row in the nature table so the table still adds up
    manual_row = next(item for item in data["expense_natures"] if item["key"] == "unrecorded_manual")
    assert manual_row["current"] == pytest.approx(1.5e9) and manual_row["budget"] is None


def test_operating_cost_includes_5111_so_closed_years_are_not_free():
    """After the year-end transfer a closed year's project cost sits on 5111 (1117 nets to zero). Regression: the
    dashboards once read only 1117 and showed cost 0 / profit ≈ revenue for every year up to 1403."""
    from app.features.budget_dashboard import service as budget_service

    assert "5111" in budget_service._OPERATING_COST_CODES and "1117" in budget_service._OPERATING_COST_CODES
    for sql in (budget_service._pnls_sql(1403, 1, 12), budget_service._natures_sql(1403, 1, 12)):
        assert "'5111'" in sql
    # 5111 is part of the formula now, so it must not be reported as an «excluded» account either
    assert "'5111'" in budget_service._excluded_sql(1403, 1, 12)  # appears only inside the NOT IN list
