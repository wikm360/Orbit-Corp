"""Response schemas of the management budget-vs-performance dashboard (Rahkaran financial DB)."""

from pydantic import BaseModel


class PnlMetrics(BaseModel):
    """Profit & loss aggregates of one period (fiscal year months 1..to_month), all amounts in Rial."""

    revenue_total: float = 0.0
    revenue_operating: float = 0.0
    revenue_non_operating: float = 0.0
    # Sales composition slices shown in the revenue pie
    revenue_contract: float = 0.0  # فروش کالا و خدمات (درآمد پیمان)
    revenue_asset_sales: float = 0.0  # فروش دارایی/املاک
    revenue_other_operating: float = 0.0  # سایر درآمدهای عملیاتی
    revenue_other: float = 0.0  # سایر درآمدها (غیرعملیاتی)
    expense_total: float = 0.0
    expense_operating: float = 0.0
    expense_non_operating: float = 0.0
    expense_payroll: float = 0.0
    expense_depreciation: float = 0.0
    expense_subcontract: float = 0.0
    expense_financial: float = 0.0
    operating_profit: float = 0.0  # درآمد عملیاتی − هزینه عملیاتی
    profit_before_tax: float = 0.0  # کل درآمد − کل هزینه


class ExpenseNature(BaseModel):
    """One cost-nature bucket of the bottom comparison chart (current vs prior-year same months)."""

    key: str
    title: str
    current: float
    previous: float


class SalesMixSlice(BaseModel):
    key: str
    title: str
    current: float
    previous: float


class Balances(BaseModel):
    """Balance-sheet figures accumulated up to the end of the selected month, in Rial."""

    bank: float = 0.0  # موجودی نقد و بانک
    receivables_trade: float = 0.0  # دریافتنی تجاری (1113)
    receivables_other: float = 0.0  # سایر دریافتنی‌ها (1114)
    receivables_party: float = 0.0  # دریافتنی تجاری دارای طرف‌حساب شخص/شرکت
    payables: float = 0.0  # پرداختنی‌ها (2112/2113/2114)


class Ratios(BaseModel):
    """Management ratios; None when the denominator is zero (front shows «—»)."""

    payroll_to_operating_revenue: float | None = None
    payroll_to_operating_revenue_with_subcontract: float | None = None
    payroll_to_operating_revenue_without_subcontract: float | None = None
    profit_margin: float | None = None
    operating_margin: float | None = None
    non_operating_revenue_share: float | None = None
    non_operating_expense_share: float | None = None
    receivables_to_payables_total: float | None = None
    receivables_to_payables_trade: float | None = None


class FiscalYearOption(BaseModel):
    fiscal_year: int
    start_jalali: str | None = None
    end_jalali: str | None = None
    closing_state: str | None = None
    voucher_count: int | None = None
    is_current: bool = False  # سال مالی جاری طبق ai.data_freshness (پیش‌فرض داشبورد)


class BudgetDashboardResponse(BaseModel):
    fiscal_year: int
    to_month: int
    period_label: str  # مثلا «مهر ۱۴۰۴ تا مرداد ۱۴۰۵»
    comparison_label: str  # دوره‌ی مقایسه (سال قبل مشابه)
    unit: str = "rial"
    data_as_of: dict[str, str] = {}
    current: PnlMetrics
    previous: PnlMetrics
    ratios_current: Ratios
    ratios_previous: Ratios
    balances_current: Balances
    balances_previous: Balances
    expense_natures: list[ExpenseNature] = []
    sales_mix: list[SalesMixSlice] = []
    average_headcount_current: float | None = None
    average_headcount_previous: float | None = None
    budget_note: str = (
        "مقایسه با بودجه (برنامه عملکرد) در فاز بعدی با خواندن فایل بودجه فعال می‌شود؛ "
        "در این نسخه مقایسه با دوره‌ی مشابه سال قبل است."
    )
