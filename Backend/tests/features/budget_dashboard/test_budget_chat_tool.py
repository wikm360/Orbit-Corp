"""`budget_performance` chat tool: the dashboard's own numbers rendered for the model; same gating as the other accounting tools."""

import json
import uuid

import pytest

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.features.agent.tools.registry import build_default_registry
from app.features.auth.models import User, UserRole
from app.features.budget_dashboard import chat_tool, service
from app.features.budget_dashboard.schemas import (
    Balances,
    BudgetDashboardResponse,
    BudgetVersionSummary,
    ExcludedAccount,
    FiscalYearOption,
    ManualInputsSummary,
    PnlMetrics,
    Ratios,
)
from app.features.chat.models import Conversation, ConversationType

T = 1e9


def _response(with_budget: bool) -> BudgetDashboardResponse:
    current = PnlMetrics(revenue_operating=2048.1 * T, expense_operating=1596.1 * T, gross_profit=452.0 * T, expense_admin=45.3 * T,
                         revenue_other_operating=0.0, operating_profit=406.7 * T, expense_financial=1.5 * T, profit_before_tax=405.2 * T)
    budget = PnlMetrics(revenue_operating=2100 * T, expense_operating=1500 * T, gross_profit=600 * T, profit_before_tax=500 * T) if with_budget else None
    version = BudgetVersionSummary(
        id=uuid.uuid4(), fiscal_year=1405, version_number=1, status="approved", approval_date="1404/06/20", source_filename="b.xlsx",
        unit="million_rial", annual_operating_revenue=5e10, uploaded_at="2026-09-01T00:00:00Z",
    ) if with_budget else None
    return BudgetDashboardResponse(
        fiscal_year=1405, from_month=1, to_month=2, period_label="مهر ۱۴۰۵ تا آبان ۱۴۰۵", current=current,
        ratios_current=Ratios(profit_margin=0.198), balances_current=Balances(bank=10 * T), budget=budget, budget_version=version,
        budget_factor=0.04 if with_budget else None, manual_inputs=ManualInputsSummary(unrecorded_operating_revenue=3 * T),
        excluded_accounts=[ExcludedAccount(code="5110", title="بهای تمام‌شده کالای فروش رفته", amount=269.3 * T)],
    )


def test_formatter_quotes_the_dashboard_chain_and_flags_exclusions():
    text = chat_tool.format_dashboard(_response(True))
    assert "درآمد عملیاتی (4110): 2,048.1 میلیارد ریال" in text and "| بودجه: 2,100.0 میلیارد ریال" in text
    assert "سود قبل از کسر مالیات: 405.2 میلیارد ریال" in text
    assert "5110" in text and "بیرون از فرمول" in text  # excluded accounts are named, not silently dropped
    assert "ورودی‌های دستی" in text and "ضریب تحقق" in text and "19.8٪" in text and "سال کامل نیست" in text


def test_formatter_without_an_approved_budget_says_so():
    text = chat_tool.format_dashboard(_response(False))
    assert "بودجه‌ی مصوبی ثبت نشده" in text and "| بودجه:" not in text


def _user(access: bool) -> User:
    return User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.USER, accounting_access=access)


@pytest.mark.asyncio
async def test_tool_gating_and_execution(monkeypatch):
    monkeypatch.setattr(get_settings(), "rahkaran_db_enabled", True)
    registry = build_default_registry()
    personal = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=uuid.uuid4(), title="t")
    group = Conversation(id=uuid.uuid4(), type=ConversationType.PROJECT_GROUP, project_id=uuid.uuid4(), title="g")
    offered = lambda u, conv: "budget_performance" in [t["function"]["name"] for t in registry.to_openai_tools(UserContext(user=u), conv)]
    assert offered(_user(True), personal) and not offered(_user(False), personal) and not offered(_user(True), group)
    monkeypatch.setattr(get_settings(), "rahkaran_db_enabled", False)
    assert "budget_performance" not in [t.name for t in build_default_registry()._tools.values()]

    seen: dict = {}

    async def fake_years():
        return [FiscalYearOption(fiscal_year=1405, is_current=True), FiscalYearOption(fiscal_year=1404)]

    async def fake_build(*, fiscal_year, from_month, to_month, db):
        seen.update(fiscal_year=fiscal_year, from_month=from_month, to_month=to_month)
        return _response(True)

    monkeypatch.setattr(service, "list_fiscal_years", fake_years)
    monkeypatch.setattr(service, "build_dashboard", fake_build)
    monkeypatch.setattr(get_settings(), "rahkaran_db_enabled", True)
    registry = build_default_registry()
    result = await registry.dispatch("budget_performance", json.dumps({"to_month": 2}), db=None, context=UserContext(user=_user(True)), conversation=personal)
    assert seen == {"fiscal_year": 1405, "from_month": 1, "to_month": 2} and "عملکرد در برابر بودجه" in result.text
    bad = await registry.dispatch("budget_performance", json.dumps({"from_month": 5, "to_month": 2}), db=None, context=UserContext(user=_user(True)), conversation=personal)
    assert "نامعتبر" in bad.text
    denied = await registry.dispatch("budget_performance", "{}", db=None, context=UserContext(user=_user(False)), conversation=personal)
    assert denied.text.startswith("Permission Denied")
