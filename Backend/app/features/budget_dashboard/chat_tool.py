"""Chat/agent tool `budget_performance`: the budget dashboard's own numbers, for the chat.

The company P&L chain, ratios, balances and the approved budget live partly outside Rahkaran (budget versions and the manual
monthly inputs are in Postgres), so `ask_accounting_db` can never answer «actual vs budget». This tool calls the SAME
`build_dashboard` the dashboard endpoint calls — one definition, no model-written SQL — and renders it as text the model must quote.
Same access as the dashboard (`can_use_accounting`) and never in a group chat (the reply is broadcast to members without access).
"""

from typing import Any

from app.core.dependencies import UserContext
from app.core.exceptions import BadRequestError, ForbiddenError
from app.features.agent.schemas import ToolExecutionResult
from app.features.agent.tools.base import BaseTool
from app.features.budget_dashboard import service
from app.features.budget_dashboard.schemas import BudgetDashboardResponse, PnlMetrics
from app.features.chat.models import Conversation, ConversationType

# (label, PnlMetrics field, sign shown) in the finance team's chain order
_CHAIN: list[tuple[str, str]] = [
    ("درآمد عملیاتی (4110)", "revenue_operating"),
    ("هزینه‌ی عملیاتی (1117+5111+5112+6113+6112)", "expense_operating"),
    ("سود ناخالص", "gross_profit"),
    ("هزینه‌های اداری و تشکیلاتی (6213)", "expense_admin"),
    ("سایر درآمدهای عملیاتی (4113)", "revenue_other_operating"),
    ("سایر هزینه‌های عملیاتی (5110)", "expense_other_operating"),
    ("سود عملیاتی", "operating_profit"),
    ("هزینه‌های مالی (6211)", "expense_financial"),
    ("سایر درآمدهای غیرعملیاتی (4114)", "revenue_non_operating"),
    ("سود قبل از کسر مالیات", "profit_before_tax"),
]


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value / 1e9:,.1f} میلیارد ریال ({value:,.0f} ریال)"


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:,.1f}٪"


def format_dashboard(data: BudgetDashboardResponse) -> str:
    """Pure renderer (unit-tested): the model quotes this text, it must never need to compute anything."""
    lines = [
        f"عملکرد در برابر بودجه — سال مالی {data.fiscal_year}، بازه: {data.period_label} (ماه مالی {data.from_month} تا {data.to_month}؛ مهر=1).",
        "منبع: همان داشبورد بودجه‌ی پلتفرم (راهکاران + ورودی‌های دستی ماهانه + بودجه‌ی مصوب)؛ اعداد را عیناً نقل کن و خودت محاسبه نکن.",
    ]
    freshness = {k: v for k, v in data.data_as_of.items() if "تاریخ جلالی آخرین سند" in k or "سال مالی جاری" in k}
    if freshness:
        lines.append("تازگی داده: " + "؛ ".join(f"{k}: {v}" for k, v in freshness.items()))
    budget: PnlMetrics | None = data.budget
    lines.append("")
    lines.append("زنجیره‌ی سود و زیان (واقعی" + (" | بودجه‌ی تعدیل‌شده" if budget else "") + "):")
    for label, field in _CHAIN:
        actual = getattr(data.current, field)
        suffix = f" | بودجه: {_money(getattr(budget, field))}" if budget else ""
        lines.append(f"- {label}: {_money(actual)}{suffix}")
    lines.append("")
    if budget:
        version = data.budget_version
        lines.append(
            f"بودجه: نسخه‌ی {version.version_number if version else '؟'} ({version.status if version else ''}، تصویب {version.approval_date if version else '—'}). "
            f"ضریب تحقق (درآمد واقعی بازه ÷ درآمد سالانه‌ی بودجه): {_pct(data.budget_factor)}. "
            "درآمد عملیاتی بودجه از برنامه‌ی ماهانه همان ماه‌هاست، هزینه‌ی عملیاتی = جمع ستون‌های ماهانه‌ی فایل × ضریب و بقیه‌ی اقلام = بودجه‌ی سالانه × ضریب."
        )
    else:
        lines.append(f"بودجه: {data.budget_note}")
    manual = data.manual_inputs
    if manual.unrecorded_operating_revenue or manual.unrecorded_operating_expense or manual.manual_headcount_months:
        lines.append(
            f"ورودی‌های دستی بازه (داخل اعداد بالا حساب شده): درآمد ثبت‌نشده {_money(manual.unrecorded_operating_revenue)}، "
            f"هزینه‌ی ثبت‌نشده {_money(manual.unrecorded_operating_expense)}، ماه‌های دارای تعداد نفرات دستی {manual.manual_headcount_months}."
        )
    ratios = data.ratios_current
    lines.append(
        f"نسبت‌ها: حاشیه سود قبل از مالیات {_pct(ratios.profit_margin)}، حاشیه سود عملیاتی {_pct(ratios.operating_margin)}، "
        f"حقوق به درآمد عملیاتی {_pct(ratios.payroll_to_operating_revenue)}."
    )
    balances = data.balances_current
    lines.append(
        f"مانده‌ها تا پایان بازه: نقد و بانک {_money(balances.bank)}، دریافتنی تجاری {_money(balances.receivables_trade)}، پرداختنی {_money(balances.payables)}."
    )
    if data.average_headcount_current is not None:
        lines.append(f"میانگین نیروی انسانی بازه: {data.average_headcount_current:,.0f} نفر.")
    if data.excluded_accounts:
        lines.append(
            "حساب‌های سود و زیان بیرون از فرمول مالی (در سود نیامده‌اند): "
            + "؛ ".join(f"{a.code} {a.title}: {_money(a.amount)}" for a in data.excluded_accounts[:6])
        )
    if data.fiscal_year and data.to_month < 12:
        lines.append(f"توجه: بازه تا ماه مالی {data.to_month} است؛ سال کامل نیست.")
    return "\n".join(lines)


class BudgetPerformanceTool(BaseTool):
    name = "budget_performance"
    description = (
        "Actual-vs-budget performance of the whole company for a fiscal year and fiscal-month range, exactly as the platform's "
        "budget dashboard shows it: operating revenue/cost, gross/operating profit, admin and financial expense, profit before tax, "
        "management ratios, cash/receivable/payable balances, the revenue-scaled approved budget and the manual monthly inputs. "
        "Use it for ANY question about the budget (بودجه، تحقق بودجه، انحراف از بودجه) and for the company's official profit figures that "
        "must match the dashboard. Rahkaran has no budget, so ask_accounting_db cannot answer budget questions. Quote the returned figures exactly."
    )
    parameters = {
        "type": "object",
        "properties": {
            "fiscal_year": {
                "type": "integer",
                "description": "Fiscal year label, e.g. 1405 (مهر 1405 …). Omit for the current fiscal year.",
            },
            "from_month": {"type": "integer", "description": "First fiscal month (1=مهر … 12=شهریور). Default 1."},
            "to_month": {"type": "integer", "description": "Last fiscal month (1=مهر … 12=شهریور). Default 12 (the whole year so far; months without data are simply empty)."},
        },
        "required": [],
    }

    def is_available_for(self, context: UserContext | None = None, conversation: Conversation | None = None) -> bool:
        return (
            context is not None
            and context.can_use_accounting
            and not (conversation is not None and conversation.type == ConversationType.PROJECT_GROUP)
        )

    async def execute(
        self,
        *,
        db,
        context: UserContext,
        conversation: Conversation,
        fiscal_year: int | None = None,
        from_month: int | None = None,
        to_month: int | None = None,
        **_: Any,
    ) -> ToolExecutionResult:
        if not context.can_use_accounting:
            raise ForbiddenError("Accounting access is required for the budget figures.")
        if conversation.type == ConversationType.PROJECT_GROUP:
            raise ForbiddenError("Budget figures cannot be shown in a group chat.")
        years = await service.list_fiscal_years()
        if fiscal_year is None:
            current = next((y for y in years if y.is_current), years[0] if years else None)
            if current is None:
                return ToolExecutionResult(text="سال مالی‌ای برای محاسبه پیدا نشد.")
            fiscal_year = current.fiscal_year
        start = from_month or 1
        end = to_month or 12
        if not (1 <= start <= 12 and 1 <= end <= 12) or start > end:
            return ToolExecutionResult(text="بازه‌ی ماه مالی نامعتبر است (1=مهر … 12=شهریور و ماه شروع ≤ ماه پایان).")
        try:
            data = await service.build_dashboard(fiscal_year=int(fiscal_year), from_month=start, to_month=end, db=db)
        except BadRequestError as exc:
            return ToolExecutionResult(text=f"محاسبه‌ی عملکرد ممکن نشد: {exc.detail}")
        return ToolExecutionResult(text=format_dashboard(data))
