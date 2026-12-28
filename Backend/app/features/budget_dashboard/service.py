"""Builds the management budget-vs-performance dashboard from the Rahkaran SQL Server.

Every statement is a hand-written, fixed T-SQL against the read-only semantic layer (`ai.*` views);
the only parameters are validated integers (fiscal year, fiscal month), so no model-generated SQL
and no validator loop is involved here. Heavy aggregates run on `ai.ledger_lines`, which is already
materialized server-side (`ai.ledger_lines_mat`); at the current data size (~700K rows, indexed by
fiscal_year) each aggregate returns in well under a second, so no additional caching layer is needed.

Definitions (the finance team's, by 4-digit GL code of `ai.ledger_lines.gl_code`):
- Period = fiscal year `fiscal_month_no` from_month..to_month (fiscal month 1 = مهر of the labeled year).
- Operating revenue = 4110; other operating revenue = 4113; non-operating revenue = 4114
  (amount = −net_debit, credit is revenue).
- Operating cost = 1117 + 5111 + 5112 + 6113 + 6112; admin = 6213; other operating expense = 5110; financial = 6211.
  5111 is where the year-end voucher moves the year's 1117 (work in progress): after that transfer 1117 nets to zero, so a
  closed year's cost lives ONLY on 5111. During an open year 5111 is empty, so adding it never double counts.
- Gross profit = 4110 − operating cost; operating profit = gross − 6213 + 4113 − 5110;
  profit before tax = operating profit − 6211 + 4114.
- Any other P&L account (e.g. 5114) is outside the formula and is only reported in
  `excluded_accounts`.
- Vouchers: is_valid_for_reports=1 (موقت/بررسی‌شده/قطعی؛ یادداشت خارج). P&L uses is_regular=1
  (open/close vouchers excluded); balances additionally include opening vouchers (is_opening=1).
- Budget: factor = 4110 of the period ÷ the workbook's annual operating revenue. Revenue budget = the
  workbook's monthly plan (sheet 9) of the selected months; operating-cost budget = the SUM of all 12 monthly
  columns of materials, labor and overhead (`expense_operating_monthly_sum`) × factor; every other item (profits
  included) = annual amount × factor.
  There is deliberately no prior-year comparison.
"""

import asyncio
import hashlib
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.features.budget_dashboard.schemas import (
    Balances,
    BudgetDashboardResponse,
    ExpenseNature,
    FiscalYearOption,
    PnlMetrics,
    Ratios,
    SalesMixSlice,
    BudgetVersionSummary,
    BudgetLineRead,
    BudgetImportRead,
    ExcludedAccount,
    ManualInputsSummary,
    PeriodInputRow,
)
from app.features.db_connector.executor import data_freshness, execute_query
from app.features.budget_dashboard.models import BudgetLine, BudgetPeriodInput, BudgetVersion
from app.features.budget_dashboard.parser import parse_budget_workbook
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError

JALALI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]


def _normalize_approval_date(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    translated = value.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    match = re.fullmatch(r"(1[34]\d{2})/(0[1-9]|1[0-2])/([0-3]\d)", translated)
    if not match:
        raise BadRequestError("تاریخ تصویب را با قالب سال/ماه/روز شمسی وارد کنید؛ نمونه: 1405/06/31")
    year, month, day = map(int, match.groups())
    month_days = 31 if month <= 6 else 30
    if day < 1 or day > month_days or (month == 12 and day > 30):
        raise BadRequestError("روز واردشده در تاریخ تصویب معتبر نیست")
    return f"{year:04d}/{month:02d}/{day:02d}"

# Cost-nature buckets of the bottom chart, in display order; anything else falls under «سایر هزینه‌ها».
# Keys follow the accountant taxonomy file (docs/mehvargostar_code.xlsx, Detail_Income_Cost column).
_NATURE_KEYS: dict[str, tuple[str, str]] = {
    "حقوق": ("payroll", "حقوق و دستمزد"),
    "پیمانکاران": ("subcontract", "پیمانکاران و حق‌الزحمه"),
    "تعمیرات": ("repairs", "تعمیرات و نگهداری"),
    "مواد و مصالح": ("materials", "مواد و مصالح"),
    "سوخت": ("fuel", "سوخت"),
    "اجاره ماشین/ تجهیز": ("machine_rent", "اجاره ماشین‌آلات و تجهیز"),
    "استهلاک": ("depreciation", "استهلاک"),
    "خوراک و پذیرایی": ("food", "خوراک و پذیرایی"),
    "بیمه و عوارض": ("insurance", "بیمه و عوارض"),
    "حمل و نقل و انبارداری": ("transport", "حمل و نقل و انبارداری"),
    "لوازم و مواد مصرفی": ("consumables", "لوازم و مواد مصرفی"),
    "ایمنی و بهداشت": ("safety", "ایمنی و بهداشت"),
    "سود و کارمزد وامها": ("loan_interest", "سود و کارمزد وام‌ها"),
    "هزینه های بانکی": ("bank_charges", "هزینه‌های بانکی"),
    "اجاره محل": ("premises_rent", "اجاره محل"),
    "تعالی سازمانی": ("org_excellence", "تعالی سازمانی"),
    "ناریه": ("wages", "ناریه"),
    "قطعات": ("parts", "قطعات"),
    "لاستیک": ("tires", "لاستیک"),
    "روغن": ("oil", "روغن"),
    "فیلتر": ("filters", "فیلتر"),
}

# The accountant file lists قطعات/لاستیک/روغن/فیلتر as SLs 511006..511009, but those SLs are never
# posted — the actual costs sit on 111780/111781 repairs with these DLLevel6 detail codes. Splitting
# them out here reproduces the PDF bottom-chart breakdown while keeping the sum equal to the total.
_LEVEL6_NATURE_CASE = """
    CASE
        WHEN expense_item_dl_code = '901050' THEN N'قطعات'
        WHEN expense_item_dl_code = '901004' THEN N'لاستیک'
        WHEN expense_item_dl_code = '901002' THEN N'روغن'
        WHEN expense_item_dl_code = '901051' THEN N'فیلتر'
        WHEN detail_category IS NULL OR detail_category = N'' THEN N'سایر'
        ELSE detail_category
    END"""

REVENUE_CLASS = "pnl_class LIKE N'%revenue%'"

# The finance team defines every figure by 4-digit GL codes (gl_code prefix); the dashboard follows that
# definition literally. Anything else posted to the P&L is reported separately as "excluded".
_GL4 = "LEFT(gl_code, 4)"
_OPERATING_COST_CODES = ("1117", "5111", "5112", "6113", "6112")
_ADMIN_CODE = "6213"
_FINANCIAL_CODE = "6211"
_OTHER_OPERATING_COST_CODE = "5110"  # «سایر هزینه‌های عملیاتی»: below gross profit, not part of operating cost
_EXPENSE_CODES = (*_OPERATING_COST_CODES, _ADMIN_CODE, _OTHER_OPERATING_COST_CODE, _FINANCIAL_CODE)
_REVENUE_CODES = ("4110", "4113", "4114")


def _codes(*codes: str) -> str:
    return "(" + ", ".join(f"'{code}'" for code in codes) + ")"


def _period_filter(fiscal_year: int, from_month: int, to_month: int) -> str:
    # fiscal_year is int-validated upstream (FastAPI ge/le), so inlining is safe.
    return f"(fiscal_year = {fiscal_year} AND fiscal_month_no BETWEEN {from_month} AND {to_month})"


_BASE_FILTER = "is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL"


def _pnls_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    in_chain = f"{_GL4} IN {_codes(*_EXPENSE_CODES)}"
    return f"""
    SELECT
        SUM(CASE WHEN {_GL4} = '4110' THEN -net_debit ELSE 0 END) AS revenue_operating,
        SUM(CASE WHEN {_GL4} = '4113' THEN -net_debit ELSE 0 END) AS revenue_other_operating,
        SUM(CASE WHEN {_GL4} = '4114' THEN -net_debit ELSE 0 END) AS revenue_non_operating,
        SUM(CASE WHEN {_GL4} = '4114' AND detail_category = N'فروش دارائی' THEN -net_debit ELSE 0 END) AS revenue_asset_sales,
        SUM(CASE WHEN {_GL4} IN {_codes(*_OPERATING_COST_CODES)} THEN net_debit ELSE 0 END) AS expense_operating,
        SUM(CASE WHEN {_GL4} = '{_ADMIN_CODE}' THEN net_debit ELSE 0 END) AS expense_admin,
        SUM(CASE WHEN {_GL4} = '{_OTHER_OPERATING_COST_CODE}' THEN net_debit ELSE 0 END) AS expense_other_operating,
        SUM(CASE WHEN {_GL4} = '{_FINANCIAL_CODE}' THEN net_debit ELSE 0 END) AS expense_financial,
        SUM(CASE WHEN {in_chain} AND detail_category = N'حقوق' THEN net_debit ELSE 0 END) AS expense_payroll,
        SUM(CASE WHEN {in_chain} AND detail_category = N'استهلاک' THEN net_debit ELSE 0 END) AS expense_depreciation,
        SUM(CASE WHEN {in_chain} AND detail_category = N'پیمانکاران' THEN net_debit ELSE 0 END) AS expense_subcontract
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND {_period_filter(fiscal_year, from_month, to_month)}
    """


def _excluded_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    """P&L accounts outside the finance formula (e.g. 5114) with their net amounts."""
    return f"""
    SELECT {_GL4} AS excluded_code, MAX(gl_title) AS excluded_title, SUM(net_debit) AS excluded_net_debit
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND {_period_filter(fiscal_year, from_month, to_month)}
          AND {_GL4} NOT IN {_codes(*_REVENUE_CODES, *_EXPENSE_CODES)}
    GROUP BY {_GL4}
    HAVING SUM(net_debit) <> 0
    ORDER BY ABS(SUM(net_debit)) DESC
    """


def _natures_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    return f"""
    SELECT {_LEVEL6_NATURE_CASE} AS title,
           SUM(net_debit) AS cur_amount
    FROM ai.ledger_lines
    WHERE {_BASE_FILTER} AND NOT ({REVENUE_CLASS}) AND {_GL4} IN {_codes(*_EXPENSE_CODES)}
          AND {_period_filter(fiscal_year, from_month, to_month)}
    GROUP BY {_LEVEL6_NATURE_CASE}
    HAVING SUM(net_debit) <> 0
    ORDER BY cur_amount DESC
    """


def _balances_sql(fiscal_year: int, to_month: int) -> str:
    return f"""
    SELECT
        SUM(CASE WHEN LEFT(gl_code, 4) IN ('1110', '1111') THEN net_debit ELSE 0 END) AS bank,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1113' THEN net_debit ELSE 0 END) AS ar_trade,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1114' THEN net_debit ELSE 0 END) AS ar_other,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1113' AND counterparty_party_id IS NOT NULL THEN net_debit ELSE 0 END) AS ar_party,
        SUM(CASE WHEN LEFT(gl_code, 4) IN ('2112', '2113', '2114') THEN -net_debit ELSE 0 END) AS payables
    FROM ai.ledger_lines
    WHERE is_valid_for_reports = 1 AND (is_regular = 1 OR is_opening = 1)
      AND fiscal_year = {fiscal_year} AND fiscal_month_no <= {to_month}
      AND LEFT(gl_code, 4) IN ('1110', '1111', '1113', '1114', '2112', '2113', '2114')
    """


def _headcount_sql(ym_from: int, ym_to: int) -> str:
    """Employees paid per Jalali year-month (the average over the range is taken in Python so that months with a
    manual headcount can replace the database's count)."""
    return f"""
    SELECT issue_year_month, COUNT(*) AS payroll_headcount
    FROM ai.payroll_monthly WHERE issue_year_month BETWEEN {ym_from} AND {ym_to} GROUP BY issue_year_month
    """


def _average_headcount(fiscal_year: int, from_month: int, to_month: int, db_counts: dict[int, int], manual: dict[int, int]) -> tuple[float | None, int]:
    """Monthly average of paid headcount over the range; a manual value replaces the database count of its month."""
    values: list[int] = []
    manual_months = 0
    for month in range(from_month, to_month + 1):
        year, jalali_month = _fiscal_month_to_jalali(fiscal_year, month)
        if month in manual:
            values.append(manual[month])
            manual_months += 1
        elif year * 100 + jalali_month in db_counts:
            values.append(db_counts[year * 100 + jalali_month])
    return (sum(values) / len(values) if values else None), manual_months


async def _load_period_inputs(db: AsyncSession, fiscal_year: int, from_month: int, to_month: int) -> list[BudgetPeriodInput]:
    result = await db.execute(
        select(BudgetPeriodInput).where(
            BudgetPeriodInput.fiscal_year == fiscal_year,
            BudgetPeriodInput.fiscal_month.between(from_month, to_month),
        )
    )
    return list(result.scalars().all())


def _to_row(month: int, entry: BudgetPeriodInput | None) -> PeriodInputRow:
    if entry is None:
        return PeriodInputRow(fiscal_month=month)
    return PeriodInputRow(
        fiscal_month=month,
        headcount=entry.headcount,
        unrecorded_operating_revenue=float(entry.unrecorded_operating_revenue),
        unrecorded_operating_expense=float(entry.unrecorded_operating_expense),
    )


async def list_period_inputs(db: AsyncSession, fiscal_year: int) -> list[PeriodInputRow]:
    """All 12 fiscal months of a year (empty months included) for the management form."""
    by_month = {entry.fiscal_month: entry for entry in await _load_period_inputs(db, fiscal_year, 1, 12)}
    return [_to_row(month, by_month.get(month)) for month in range(1, 13)]


async def save_period_inputs(db: AsyncSession, fiscal_year: int, rows: list[PeriodInputRow], *, updated_by: uuid.UUID) -> list[PeriodInputRow]:
    """Upserts the given months; a month left completely empty is removed."""
    months = [row.fiscal_month for row in rows]
    if len(set(months)) != len(months):
        raise BadRequestError("هر ماه مالی فقط یک بار می‌تواند در فهرست باشد")
    existing = {entry.fiscal_month: entry for entry in await _load_period_inputs(db, fiscal_year, 1, 12)}
    for row in rows:
        entry = existing.get(row.fiscal_month)
        empty = row.headcount is None and row.unrecorded_operating_revenue == 0 and row.unrecorded_operating_expense == 0
        if empty:
            if entry is not None:
                await db.delete(entry)
            continue
        if entry is None:
            entry = BudgetPeriodInput(fiscal_year=fiscal_year, fiscal_month=row.fiscal_month)
            db.add(entry)
        entry.headcount = row.headcount
        entry.unrecorded_operating_revenue = Decimal(str(row.unrecorded_operating_revenue))
        entry.unrecorded_operating_expense = Decimal(str(row.unrecorded_operating_expense))
        entry.updated_by = updated_by
    await db.commit()
    return await list_period_inputs(db, fiscal_year)


def _fiscal_years_sql() -> str:
    return """
    SELECT fiscal_year, start_jalali, end_jalali, closing_state, voucher_count
    FROM ai.fiscal_years ORDER BY fiscal_year DESC
    """


def _fiscal_month_to_jalali(fiscal_year: int, fiscal_month: int) -> tuple[int, int]:
    """Fiscal month k (1..12) of year y: k<=6 → month 6+k of jalali year y, else month k−6 of y+1."""
    if fiscal_month <= 6:
        return fiscal_year, 6 + fiscal_month
    return fiscal_year + 1, fiscal_month - 6


def _payroll_month_range(fiscal_year: int, from_month: int, to_month: int) -> tuple[int, int]:
    first = _fiscal_month_to_jalali(fiscal_year, from_month)[0] * 100 + _fiscal_month_to_jalali(fiscal_year, from_month)[1]
    last_y, last_m = _fiscal_month_to_jalali(fiscal_year, to_month)
    return first, last_y * 100 + last_m


def period_label(fiscal_year: int, from_month: int, to_month: int) -> str:
    start_y, start_m = _fiscal_month_to_jalali(fiscal_year, from_month)
    end_y, end_m = _fiscal_month_to_jalali(fiscal_year, to_month)
    return f"{JALALI_MONTHS[start_m - 1]} {start_y} تا {JALALI_MONTHS[end_m - 1]} {end_y}"


def _derive(metrics: PnlMetrics) -> PnlMetrics:
    """Fills the chain figures from the inputs. Actual and budget go through the same function."""
    gross_profit = metrics.revenue_operating - metrics.expense_operating
    operating_profit = gross_profit - metrics.expense_admin + metrics.revenue_other_operating - metrics.expense_other_operating
    return metrics.model_copy(update={
        "revenue_contract": metrics.revenue_operating,
        "revenue_total": metrics.revenue_operating + metrics.revenue_other_operating + metrics.revenue_non_operating,
        "expense_non_operating": metrics.expense_financial,
        "expense_total": metrics.expense_operating + metrics.expense_admin + metrics.expense_other_operating + metrics.expense_financial,
        "gross_profit": gross_profit,
        "operating_profit": operating_profit,
        "profit_before_tax": operating_profit - metrics.expense_financial + metrics.revenue_non_operating,
    })


def _row_to_metrics(row: dict | None) -> PnlMetrics:
    if not row:
        return PnlMetrics()
    value = lambda key: float(row.get(key) or 0)  # noqa: E731
    revenue_non_operating = value("revenue_non_operating")
    revenue_asset_sales = value("revenue_asset_sales")
    return _derive(PnlMetrics(
        revenue_operating=value("revenue_operating"),
        revenue_other_operating=value("revenue_other_operating"),
        revenue_non_operating=revenue_non_operating,
        revenue_asset_sales=revenue_asset_sales,
        revenue_other=revenue_non_operating - revenue_asset_sales,
        expense_operating=value("expense_operating"),
        expense_admin=value("expense_admin"),
        expense_other_operating=value("expense_other_operating"),
        expense_financial=value("expense_financial"),
        expense_payroll=value("expense_payroll"),
        expense_depreciation=value("expense_depreciation"),
        expense_subcontract=value("expense_subcontract"),
    ))


def _rows_to_dicts(result) -> list[dict]:
    columns, rows = result.columns, result.rows
    return [dict(zip(columns, row)) for row in rows]


def _num(row: dict | None, key: str) -> float:
    if not row:
        return 0.0
    value = row.get(key)
    return float(value) if value is not None else 0.0


def _build_ratios(metrics: PnlMetrics, balances: Balances) -> Ratios:
    def safe(numerator: float, denominator: float) -> float | None:
        return numerator / denominator if denominator else None

    return Ratios(
        payroll_to_operating_revenue=safe(metrics.expense_payroll, metrics.revenue_operating),
        payroll_to_operating_revenue_with_subcontract=safe(
            metrics.expense_payroll + metrics.expense_subcontract, metrics.revenue_operating
        ),
        payroll_to_operating_revenue_without_subcontract=safe(
            metrics.expense_payroll, metrics.revenue_operating - metrics.expense_subcontract
        ),
        profit_margin=safe(metrics.profit_before_tax, metrics.revenue_total),
        operating_margin=safe(metrics.operating_profit, metrics.revenue_operating),
        non_operating_revenue_share=safe(metrics.revenue_non_operating, metrics.revenue_total),
        non_operating_expense_share=safe(metrics.expense_non_operating, metrics.expense_total),
        receivables_to_payables_total=safe(
            balances.receivables_trade + balances.receivables_other, balances.payables
        ),
        receivables_to_payables_trade=safe(balances.receivables_trade, balances.payables),
    )


def _map_natures(
    rows: list[dict],
    budget_lines: list[BudgetLine] | None = None,
    budget_factor: float | None = None,
) -> list[ExpenseNature]:
    """Actual cost per nature next to its revenue-scaled budget.

    Every actual bucket that has no stable key (unknown detail category or the untagged «سایر»)
    is folded into ONE `misc` row, because the workbook has a single «سایر هزینه‌ها» budget line:
    attaching it to each unknown bucket would count that budget several times.
    """
    lines_by_key = {line.category_key: line for line in (budget_lines or [])}

    def scaled_budget(key: str) -> float | None:
        line = lines_by_key.get(key)
        if line is None or budget_factor is None:
            return None
        return float(line.annual_amount) * 1_000_000 * budget_factor

    actual_by_key: dict[str, float] = {}
    titles: dict[str, str] = {}
    order: list[str] = []
    for row in rows:
        title = str(row["title"])
        key, display_title = _NATURE_KEYS.get(title, ("", title))
        canonical_key = key or "misc"
        if canonical_key not in actual_by_key:
            order.append(canonical_key)
            actual_by_key[canonical_key] = 0.0
            titles[canonical_key] = "سایر هزینه‌ها (شامل دسته‌بندی‌نشده)" if canonical_key == "misc" else display_title
        actual_by_key[canonical_key] += float(row["cur_amount"] or 0)

    natures = [
        ExpenseNature(key=key, title=titles[key], current=actual_by_key[key], budget=scaled_budget(key))
        for key in order
    ]
    # Budgeted natures with no posting in the period still show up (actual 0 vs budget).
    for key, line in lines_by_key.items():
        if key not in actual_by_key:
            natures.append(ExpenseNature(key=key, title=line.title, current=0.0, budget=scaled_budget(key)))
    return natures


def _with_unrecorded_expense(natures: list[ExpenseNature], amount: float) -> list[ExpenseNature]:
    """The manual unrecorded operating cost has no nature; it gets its own row so the table still adds up."""
    if amount <= 0:
        return natures
    return [*natures, ExpenseNature(key="unrecorded_manual", title="هزینهٔ عملیاتی ثبت‌نشده (ورودی دستی)", current=amount, budget=None)]


def _map_sales_mix(current: PnlMetrics, budget: PnlMetrics | None = None) -> list[SalesMixSlice]:
    return [
        SalesMixSlice(key="contract", title="فروش کالا و خدمات (پیمان)", current=current.revenue_contract, budget=budget.revenue_contract if budget else None),
        SalesMixSlice(key="asset_sales", title="فروش دارایی", current=current.revenue_asset_sales, budget=budget.revenue_asset_sales if budget else None),
        SalesMixSlice(key="other_operating", title="سایر درآمدهای عملیاتی", current=current.revenue_other_operating, budget=budget.revenue_other_operating if budget else None),
        SalesMixSlice(key="other", title="سایر درآمدها", current=current.revenue_other, budget=budget.revenue_other if budget else None),
    ]


def _budget_version_summary(version: BudgetVersion) -> BudgetVersionSummary:
    annual_revenue = float(version.annual_metrics.get("revenue_operating") or 0) * 1_000_000
    return BudgetVersionSummary(
        id=version.id,
        fiscal_year=version.fiscal_year,
        version_number=version.version_number,
        status=version.status,
        approval_date=version.approval_date,
        source_filename=version.source_filename,
        unit=version.unit,
        annual_operating_revenue=annual_revenue,
        uploaded_at=version.uploaded_at,
        approved_at=version.approved_at,
        validation=version.validation,
    )


def _budget_import_read(version: BudgetVersion) -> BudgetImportRead:
    return BudgetImportRead(
        **_budget_version_summary(version).model_dump(),
        lines=[BudgetLineRead(category_key=line.category_key, title=line.title, annual_amount=float(line.annual_amount), source_sheet=line.source_sheet, source_row=line.source_row) for line in version.lines],
    )


async def list_budget_versions(db: AsyncSession, fiscal_year: int | None = None) -> list[BudgetImportRead]:
    query = select(BudgetVersion).options(selectinload(BudgetVersion.lines)).order_by(BudgetVersion.fiscal_year.desc(), BudgetVersion.version_number.desc())
    if fiscal_year is not None:
        query = query.where(BudgetVersion.fiscal_year == fiscal_year)
    result = await db.execute(query)
    return [_budget_import_read(version) for version in result.scalars().all()]


async def import_budget_version(
    db: AsyncSession, *, data: bytes, filename: str, fiscal_year: int, approval_date: str | None, uploaded_by: uuid.UUID
) -> BudgetImportRead:
    manual_approval_date = _normalize_approval_date(approval_date)
    parsed = parse_budget_workbook(data)
    # The workbook states its own fiscal year in the P&L forecast header; reject uploads filed
    # under the wrong year instead of silently creating an unapprovable baseline (see approve).
    if parsed.budget_fiscal_year is not None and parsed.budget_fiscal_year != fiscal_year:
        raise BadRequestError(
            f"فایل بودجه متعلق به سال مالی {parsed.budget_fiscal_year} است و با سال مالی انتخاب‌شده {fiscal_year} نمی‌خواند؛ "
            "سال مالی درست را انتخاب کنید"
        )
    # The cover-sheet approval sentence is authoritative; the manual query param is only a
    # fallback for workbooks that omit it.
    approval_date = manual_approval_date or (_normalize_approval_date(parsed.approval_date) if parsed.approval_date else None)
    if not approval_date:
        raise BadRequestError(
            "تاریخ تصویب در فایل پیدا نشد؛ جمله‌ی «در تاریخ … به تصویب هیئت مدیره رسید» باید در شیت جلد یا 1 باشد"
        )
    digest = hashlib.sha256(data).hexdigest()
    duplicate = await db.scalar(select(BudgetVersion.id).where(BudgetVersion.fiscal_year == fiscal_year, BudgetVersion.source_sha256 == digest))
    if duplicate:
        raise ConflictError("این فایل قبلاً برای همین سال مالی بارگذاری شده است")
    next_number = int(await db.scalar(select(func.coalesce(func.max(BudgetVersion.version_number), 0)).where(BudgetVersion.fiscal_year == fiscal_year)) or 0) + 1
    version = BudgetVersion(
        fiscal_year=fiscal_year,
        version_number=next_number,
        status="draft",
        approval_date=approval_date,
        source_filename=(filename or "budget.xlsx")[:255],
        source_sha256=digest,
        source_file=data,
        unit="million_rial",
        annual_metrics=parsed.annual_metrics,
        validation=parsed.validation,
        uploaded_by=uploaded_by,
        lines=[BudgetLine(**line) for line in parsed.lines],
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    result = await db.execute(select(BudgetVersion).options(selectinload(BudgetVersion.lines)).where(BudgetVersion.id == version.id))
    return _budget_import_read(result.scalar_one())


async def delete_budget_version(db: AsyncSession, version_id: uuid.UUID) -> None:
    """Removes a version (any status) and its lines; deleting the approved baseline simply
    leaves the dashboard without a comparison target until a new version is approved."""
    result = await db.execute(select(BudgetVersion).options(selectinload(BudgetVersion.lines)).where(BudgetVersion.id == version_id))
    version = result.scalar_one_or_none()
    if version is None:
        raise NotFoundError("Budget version not found")
    await db.delete(version)
    await db.commit()


async def approve_budget_version(db: AsyncSession, version_id: uuid.UUID, *, approved_by: uuid.UUID) -> BudgetImportRead:
    result = await db.execute(select(BudgetVersion).options(selectinload(BudgetVersion.lines)).where(BudgetVersion.id == version_id).with_for_update())
    version = result.scalar_one_or_none()
    if version is None:
        raise NotFoundError("Budget version not found")
    if version.status != "draft":
        raise BadRequestError("Only draft budget versions can be approved")
    if not version.approval_date:
        raise BadRequestError("تاریخ تصویب بودجه را پیش از تأیید وارد کنید")
    active_result = await db.execute(
        select(BudgetVersion).where(BudgetVersion.fiscal_year == version.fiscal_year, BudgetVersion.status == "approved").with_for_update()
    )
    has_baseline = active_result.scalars().first() is not None
    fiscal_year_start = f"{version.fiscal_year:04d}/07/01"
    if not has_baseline and version.approval_date >= fiscal_year_start:
        raise BadRequestError("بودجه‌ی مبنا باید پیش از شروع سال مالی تصویب شده باشد")
    # Keep the first approved pre-year plan as the immutable dashboard baseline. Later approvals
    # are archived as revisions and never silently replace the comparison target.
    version.status = "revised" if has_baseline else "approved"
    version.approved_by = approved_by
    version.approved_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(version)
    result = await db.execute(select(BudgetVersion).options(selectinload(BudgetVersion.lines)).where(BudgetVersion.id == version.id))
    return _budget_import_read(result.scalar_one())


async def build_dashboard(*, fiscal_year: int, from_month: int, to_month: int, db: AsyncSession) -> BudgetDashboardResponse:
    """Runs the fixed aggregates concurrently and assembles the dashboard payload."""
    cur_from, cur_to = _payroll_month_range(fiscal_year, from_month, to_month)
    pnls_task, natures_task, excluded_task, balances_task, headcount_task = await asyncio.gather(
        execute_query(_pnls_sql(fiscal_year, from_month, to_month)),
        execute_query(_natures_sql(fiscal_year, from_month, to_month)),
        execute_query(_excluded_sql(fiscal_year, from_month, to_month)),
        execute_query(_balances_sql(fiscal_year, to_month)),
        execute_query(_headcount_sql(cur_from, cur_to)),
    )

    pnl_rows = _rows_to_dicts(pnls_task)
    balance_rows = _rows_to_dicts(balances_task)
    inputs = await _load_period_inputs(db, fiscal_year, from_month, to_month)
    unrecorded_revenue = sum(float(entry.unrecorded_operating_revenue) for entry in inputs)
    unrecorded_expense = sum(float(entry.unrecorded_operating_expense) for entry in inputs)
    manual_headcount = {entry.fiscal_month: entry.headcount for entry in inputs if entry.headcount is not None}
    # The manual "not yet recorded" amounts are part of operating revenue / operating cost everywhere
    # (cards, chain, ratios, realisation factor), exactly as if they had been posted to 4110 / the cost codes.
    base = _row_to_metrics(pnl_rows[0] if pnl_rows else None)
    current = _derive(base.model_copy(update={
        "revenue_operating": base.revenue_operating + unrecorded_revenue,
        "expense_operating": base.expense_operating + unrecorded_expense,
    }))
    balance_row = balance_rows[0] if balance_rows else None
    balances_current = Balances(
        bank=_num(balance_row, "bank"),
        receivables_trade=_num(balance_row, "ar_trade"),
        receivables_other=_num(balance_row, "ar_other"),
        receivables_party=_num(balance_row, "ar_party"),
        payables=_num(balance_row, "payables"),
    )
    db_counts = {int(row["issue_year_month"]): int(row["payroll_headcount"]) for row in _rows_to_dicts(headcount_task)}
    average_headcount, manual_headcount_months = _average_headcount(fiscal_year, from_month, to_month, db_counts, manual_headcount)

    version_result = await db.execute(
        select(BudgetVersion).options(selectinload(BudgetVersion.lines))
        .where(BudgetVersion.fiscal_year == fiscal_year, BudgetVersion.status == "approved")
        .order_by(BudgetVersion.version_number.asc())
        .limit(1)
    )
    version = version_result.scalar_one_or_none()
    budget_factor: float | None = None
    budget_metrics: PnlMetrics | None = None
    ratio_base: PnlMetrics | None = None
    revenue_source: str | None = None
    if version is not None:
        annual = version.annual_metrics
        # Finance rule: factor = operating revenue (4110) of the selected period ÷ the workbook's annual
        # «درآمد های عملیاتی». A period without any operating revenue gives factor 0 → no meaningful budget.
        annual_revenue = float(annual.get("revenue_operating") or 0)
        # Versions stored by the previous parser have another revenue/expense definition and no monthly plan.
        outdated = "expense_admin" not in annual or "expense_operating_monthly_sum" not in annual
        if outdated:
            annual_revenue = 0.0
        if annual_revenue > 0 and current.revenue_operating > 0:
            budget_factor = current.revenue_operating / (annual_revenue * 1_000_000)
            scaled = {key: float(annual.get(key) or 0) * 1_000_000 * budget_factor for key in PnlMetrics.model_fields if key in annual}
            # Finance rule: only operating revenue is NOT scaled — its budget is the workbook's monthly plan
            # (sheet 9) of exactly the selected months. EVERY other item, including gross/operating profit and
            # profit before tax, is its annual amount × factor (so budget revenue − budget cost ≠ budget profit
            # by design; the profit lines are not derived from the scheduled revenue).
            ratio_base = _derive(PnlMetrics(**scaled))  # consistent annual proportions, used for the ratios
            budget_metrics = ratio_base
            plan = annual.get("monthly_revenue_plan")
            if isinstance(plan, list) and len(plan) == 12:
                plan_revenue = sum(float(value or 0) for value in plan[from_month - 1:to_month]) * 1_000_000
                budget_metrics = ratio_base.model_copy(update={"revenue_operating": plan_revenue, "revenue_contract": plan_revenue})
                revenue_source = "schedule"
            else:
                revenue_source = "factor"
            # Finance rule: the operating-cost budget is based on the sum of the monthly columns, not the annual
            # cost. Only this line changes; ratios and profit budgets keep the annual figures.
            monthly_sum = float(annual["expense_operating_monthly_sum"]) * 1_000_000
            budget_metrics = budget_metrics.model_copy(update={"expense_operating": monthly_sum * budget_factor})

    note = ""
    if version is None:
        note = "برای این سال مالی بودجه‌ی مصوب بارگذاری نشده است؛ فقط عملکرد راهکاران نمایش داده می‌شود."
    elif "expense_admin" not in version.annual_metrics or "expense_operating_monthly_sum" not in version.annual_metrics:
        note = "این نسخه با قالب قدیمی ذخیره شده است؛ فایل بودجه را حذف و دوباره بارگذاری کنید."
    elif budget_factor is None:
        note = (
            "در این بازه هنوز درآمد عملیاتی ثبت نشده است؛ ضریب تحقق صفر می‌شود و مقایسه با بودجه معنادار نیست."
            if current.revenue_operating == 0
            else "درآمد عملیاتی بودجه معتبر نیست یا عملکرد درآمد عملیاتی منفی است؛ بودجه محاسبه نشد."
        )
    else:
        note = (
            f"ضریب تحقق درآمد عملیاتی بازه: {budget_factor:.1%}. بودجه‌ی درآمد از برنامه‌ی ماهانه‌ی فایل (شیت 9) "
            "است؛ بودجه‌ی هزینه‌ی عملیاتی جمع ستون‌های ماهانه‌ی فایل × ضریب و بودجه‌ی بقیه‌ی اقلام مبلغ سالانه × ضریب است."
            if revenue_source == "schedule"
            else f"بودجه‌ی هر قلم با ضریب تحقق درآمد عملیاتی بازه محاسبه شده است: {budget_factor:.1%}."
        )

    budget_lines = version.lines if version else []
    budget_ratios = _build_ratios(ratio_base, Balances()) if ratio_base else None
    excluded = [
        ExcludedAccount(code=str(row["excluded_code"]), title=str(row["excluded_title"] or ""), amount=float(row["excluded_net_debit"]))
        for row in _rows_to_dicts(excluded_task)
    ]
    return BudgetDashboardResponse(
        fiscal_year=fiscal_year,
        from_month=from_month,
        to_month=to_month,
        period_label=period_label(fiscal_year, from_month, to_month),
        data_as_of=await data_freshness(),
        current=current,
        ratios_current=_build_ratios(current, balances_current),
        balances_current=balances_current,
        expense_natures=_with_unrecorded_expense(_map_natures(_rows_to_dicts(natures_task), budget_lines, budget_factor), unrecorded_expense),
        manual_inputs=ManualInputsSummary(
            unrecorded_operating_revenue=unrecorded_revenue,
            unrecorded_operating_expense=unrecorded_expense,
            manual_headcount_months=manual_headcount_months,
        ),
        sales_mix=_map_sales_mix(current, budget_metrics),
        average_headcount_current=average_headcount,
        budget_factor=budget_factor,
        budget_revenue_source=revenue_source,
        excluded_accounts=excluded,
        budget_version=_budget_version_summary(version) if version else None,
        budget=budget_metrics,
        budget_ratios=budget_ratios,
        budget_note=note,
    )


async def list_fiscal_years() -> list[FiscalYearOption]:
    """Fiscal years known to Rahkaran, newest first — feeds the year selector."""
    freshness_task, years_task = await asyncio.gather(data_freshness(), execute_query(_fiscal_years_sql()))
    # data_freshness names the active fiscal year («آخرین سال با بیش از 100 سند») — it becomes the default.
    fresh_label = freshness_task.get("سال مالی جاری (آخرین سال با بیش از 100 سند)")
    try:
        current_year = int(fresh_label) if fresh_label else None
    except ValueError:
        current_year = None
    return [
        FiscalYearOption(
            fiscal_year=int(row["fiscal_year"]),
            start_jalali=row.get("start_jalali"),
            end_jalali=row.get("end_jalali"),
            closing_state=row.get("closing_state"),
            voucher_count=row.get("voucher_count"),
            is_current=int(row["fiscal_year"]) == current_year,
        )
        for row in _rows_to_dicts(years_task)
    ]
