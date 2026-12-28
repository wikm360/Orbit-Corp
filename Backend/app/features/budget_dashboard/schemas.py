"""Response schemas of the management budget-vs-performance dashboard (Rahkaran financial DB)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class PnlMetrics(BaseModel):
    """P&L of the selected fiscal-month range in the finance team's chain (all amounts in Rial):

    operating revenue (4110) − operating cost (1117+5111+5112+6113+6112) = gross profit;
    gross − admin (6213) + other operating revenue (4113) − other operating expense (5110) = operating profit;
    operating profit − financial (6211) + non-operating revenue (4114) = profit before tax.
    """

    revenue_operating: float = 0.0  # 4110
    revenue_other_operating: float = 0.0  # 4113
    revenue_non_operating: float = 0.0  # 4114
    revenue_total: float = 0.0  # sum of the three, used by ratios
    # Slices of the revenue pie
    revenue_contract: float = 0.0  # = 4110
    revenue_asset_sales: float = 0.0  # 4114: فروش دارایی
    revenue_other: float = 0.0  # 4114: the rest
    expense_operating: float = 0.0  # 1117 + 5111 + 5112 + 6113 + 6112
    expense_admin: float = 0.0  # 6213
    expense_other_operating: float = 0.0  # 5110
    expense_financial: float = 0.0  # 6211
    expense_non_operating: float = 0.0  # = expense_financial (ratio input)
    expense_total: float = 0.0  # operating + admin + other operating + financial
    expense_payroll: float = 0.0
    expense_depreciation: float = 0.0
    expense_subcontract: float = 0.0
    gross_profit: float = 0.0
    operating_profit: float = 0.0
    profit_before_tax: float = 0.0


class PeriodInputRow(BaseModel):
    """Manual inputs of one fiscal month (amounts in Rial; empty month = headcount None and zeros)."""

    fiscal_month: int = Field(ge=1, le=12)
    headcount: int | None = Field(default=None, ge=0, le=1_000_000)
    unrecorded_operating_revenue: float = Field(default=0.0, ge=0, le=1e18)
    unrecorded_operating_expense: float = Field(default=0.0, ge=0, le=1e18)


class ManualInputsSummary(BaseModel):
    """What the manual inputs contributed to the selected range (Rial); 0 / 0 / 0 when none were entered."""

    unrecorded_operating_revenue: float = 0.0
    unrecorded_operating_expense: float = 0.0
    manual_headcount_months: int = 0


class ExcludedAccount(BaseModel):
    """A P&L account that is NOT part of the finance formula (e.g. 5114) — shown so nothing vanishes silently."""

    code: str
    title: str
    amount: float  # net debit: positive = expense, negative = revenue


class ExpenseNature(BaseModel):
    """Actual and revenue-scaled budget for one expense-nature bucket."""

    key: str
    title: str
    current: float
    budget: float | None = None


class SalesMixSlice(BaseModel):
    key: str
    title: str
    current: float
    budget: float | None = None


class BudgetVersionSummary(BaseModel):
    id: UUID
    fiscal_year: int
    version_number: int
    status: str
    approval_date: str | None = None
    source_filename: str
    unit: str
    annual_operating_revenue: float
    uploaded_at: datetime
    approved_at: datetime | None = None
    validation: dict = Field(default_factory=dict)


class BudgetLineRead(BaseModel):
    category_key: str
    title: str
    annual_amount: float
    source_sheet: str
    source_row: int | None = None


class BudgetImportRead(BudgetVersionSummary):
    lines: list[BudgetLineRead] = Field(default_factory=list)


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
    from_month: int
    to_month: int
    period_label: str  # مثلا «مهر ۱۴۰۴ تا مرداد ۱۴۰۵»
    unit: str = "rial"
    data_as_of: dict[str, str] = Field(default_factory=dict)
    current: PnlMetrics
    ratios_current: Ratios
    balances_current: Balances
    expense_natures: list[ExpenseNature] = Field(default_factory=list)
    sales_mix: list[SalesMixSlice] = Field(default_factory=list)
    average_headcount_current: float | None = None
    budget_factor: float | None = None
    # "schedule": revenue budget = sum of the selected months of the workbook's monthly plan (sheet 9);
    # "factor": fallback (annual × factor) for versions stored without a monthly plan.
    budget_revenue_source: str | None = None
    excluded_accounts: list[ExcludedAccount] = Field(default_factory=list)
    manual_inputs: ManualInputsSummary = Field(default_factory=ManualInputsSummary)
    budget_version: BudgetVersionSummary | None = None
    budget: PnlMetrics | None = None
    budget_ratios: Ratios | None = None
    budget_note: str = "برای سال مالی انتخاب‌شده بودجه‌ی مصوبی ثبت نشده است."
