"""Builds the management budget-vs-performance dashboard from the Rahkaran SQL Server.

Every statement is a hand-written, fixed T-SQL against the read-only semantic layer (`ai.*` views);
the only parameters are validated integers (fiscal year, fiscal month), so no model-generated SQL
and no validator loop is involved here. Heavy aggregates run on `ai.ledger_lines`, which is already
materialized server-side (`ai.ledger_lines_mat`); at the current data size (~700K rows, indexed by
fiscal_year) each aggregate returns in well under a second, so no additional caching layer is needed.

Definitions (validated against the accountant-approved taxonomy in `ai.accounts`):
- Period = fiscal year `fiscal_month_no` 1..to_month (fiscal month 1 = مهر of the labeled year).
- Revenue = pnl_class LIKE '%revenue%'; amount = −net_debit (credit is revenue).
- Operating revenue = contract_revenue (درآمد پیمان) + other_revenue rows tagged «درآمد های عملیاتی».
- Non-operating revenue = فروش دارائی + سایر (فروش روغن سوخته، …).
- Expense = pnl_class NOT LIKE '%revenue%'; amount = net_debit. Operating expense includes project
  cost kept in WIP (GL 1117) during the year + machinery/admin/operating costs; financial/other
  expense (bank charges, loan interest) is non-operating.
- Vouchers: is_valid_for_reports=1 (موقت/بررسی‌شده/قطعی؛ یادداشت خارج). P&L uses is_regular=1
  (open/close vouchers excluded); balances additionally include opening vouchers (is_opening=1).
- Prior-year comparison = same fiscal months of fiscal_year−1.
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
)
from app.features.db_connector.executor import data_freshness, execute_query
from app.features.budget_dashboard.models import BudgetLine, BudgetVersion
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
_OPERATING_REVENUE = "(pnl_class = N'contract_revenue' OR (pnl_class = N'other_revenue' AND detail_category = N'درآمد های عملیاتی'))"
_EXPENSE_OPERATING = (
    "pnl_class IN (N'cost_of_goods_sold', N'machinery_unit_cost', N'plant_unit_cost', "
    "N'project_cost_wip', N'project_cost_recognized', N'operating_expense', N'admin_expense')"
)
_EXPENSE_NON_OPERATING = "pnl_class IN (N'financial_expense', N'other_expense')"


def _period_filter(fiscal_year: int, from_month: int, to_month: int) -> str:
    # fiscal_year is int-validated upstream (FastAPI ge/le), so inlining is safe.
    return (
        f"((fiscal_year = {fiscal_year} AND fiscal_month_no BETWEEN {from_month} AND {to_month}) "
        f"OR (fiscal_year = {fiscal_year - 1} AND fiscal_month_no BETWEEN {from_month} AND {to_month}))"
    )


def _pnls_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    return f"""
    SELECT side,
        SUM(CASE WHEN {REVENUE_CLASS} THEN -net_debit ELSE 0 END) AS revenue_total,
        SUM(CASE WHEN {_OPERATING_REVENUE} THEN -net_debit ELSE 0 END) AS revenue_operating,
        SUM(CASE WHEN pnl_class = N'other_revenue' AND (detail_category IS NULL OR detail_category <> N'درآمد های عملیاتی') THEN -net_debit ELSE 0 END) AS revenue_non_operating,
        SUM(CASE WHEN {_EXPENSE_OPERATING} THEN net_debit ELSE 0 END) AS expense_operating,
        SUM(CASE WHEN {_EXPENSE_NON_OPERATING} THEN net_debit ELSE 0 END) AS expense_non_operating,
        SUM(CASE WHEN pnl_class = N'contract_revenue' THEN -net_debit ELSE 0 END) AS revenue_contract,
        SUM(CASE WHEN pnl_class = N'other_revenue' AND detail_category = N'درآمد های عملیاتی' THEN -net_debit ELSE 0 END) AS revenue_other_operating,
        SUM(CASE WHEN pnl_class = N'other_revenue' AND detail_category = N'فروش دارائی' THEN -net_debit ELSE 0 END) AS revenue_asset_sales,
        SUM(CASE WHEN pnl_class = N'other_revenue' AND detail_category <> N'درآمد های عملیاتی' AND detail_category <> N'فروش دارائی' THEN -net_debit ELSE 0 END) AS revenue_other,
        SUM(CASE WHEN detail_category = N'حقوق' THEN net_debit ELSE 0 END) AS expense_payroll,
        SUM(CASE WHEN detail_category = N'استهلاک' THEN net_debit ELSE 0 END) AS expense_depreciation,
        SUM(CASE WHEN detail_category = N'پیمانکاران' THEN net_debit ELSE 0 END) AS expense_subcontract,
        SUM(CASE WHEN {_EXPENSE_NON_OPERATING} THEN net_debit ELSE 0 END) AS expense_financial
    FROM (
        SELECT CASE WHEN fiscal_year = {fiscal_year} THEN N'current' ELSE N'previous' END AS side,
               pnl_class, detail_category, net_debit
        FROM ai.ledger_lines
        WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL
          AND {_period_filter(fiscal_year, from_month, to_month)}
    ) t
    GROUP BY side
    """


def _natures_sql(fiscal_year: int, from_month: int, to_month: int) -> str:
    return f"""
    SELECT {_LEVEL6_NATURE_CASE} AS title,
           SUM(CASE WHEN fiscal_year = {fiscal_year} THEN net_debit ELSE 0 END) AS cur_amount,
           SUM(CASE WHEN fiscal_year = {fiscal_year - 1} THEN net_debit ELSE 0 END) AS prev_amount
    FROM ai.ledger_lines
    WHERE is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL AND NOT ({REVENUE_CLASS})
          AND {_period_filter(fiscal_year, from_month, to_month)}
    GROUP BY {_LEVEL6_NATURE_CASE}
    HAVING SUM(CASE WHEN fiscal_year = {fiscal_year} THEN net_debit ELSE 0 END) <> 0
        OR SUM(CASE WHEN fiscal_year = {fiscal_year - 1} THEN net_debit ELSE 0 END) <> 0
    ORDER BY cur_amount DESC
    """


def _balances_sql(fiscal_year: int, to_month: int) -> str:
    return f"""
    SELECT side,
        SUM(CASE WHEN LEFT(gl_code, 4) IN ('1110', '1111') THEN net_debit ELSE 0 END) AS bank,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1113' THEN net_debit ELSE 0 END) AS ar_trade,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1114' THEN net_debit ELSE 0 END) AS ar_other,
        SUM(CASE WHEN LEFT(gl_code, 4) = '1113' AND counterparty_party_id IS NOT NULL THEN net_debit ELSE 0 END) AS ar_party,
        SUM(CASE WHEN LEFT(gl_code, 4) IN ('2112', '2113', '2114') THEN -net_debit ELSE 0 END) AS payables
    FROM (
        SELECT CASE WHEN fiscal_year = {fiscal_year} THEN N'current' ELSE N'previous' END AS side,
               gl_code, counterparty_party_id, net_debit
        FROM ai.ledger_lines
        WHERE is_valid_for_reports = 1 AND (is_regular = 1 OR is_opening = 1)
          AND ((fiscal_year = {fiscal_year} AND fiscal_month_no <= {to_month}) OR (fiscal_year = {fiscal_year - 1} AND fiscal_month_no <= {to_month}))
          AND (LEFT(gl_code, 4) IN ('1110', '1111', '1113', '1114') OR LEFT(gl_code, 4) IN ('2112', '2113', '2114'))
    ) t
    GROUP BY side
    """


def _headcount_sql(ym_from: int, ym_to: int) -> str:
    return f"""
    SELECT AVG(cnt * 1.0) AS avg_headcount
    FROM (SELECT COUNT(*) AS cnt FROM ai.payroll_monthly WHERE issue_year_month BETWEEN {ym_from} AND {ym_to} GROUP BY issue_year_month) x
    """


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


def _row_to_metrics(row: dict | None) -> PnlMetrics:
    if not row:
        return PnlMetrics()
    revenue_total = float(row.get("revenue_total") or 0)
    expense_operating = float(row.get("expense_operating") or 0)
    expense_non_operating = float(row.get("expense_non_operating") or 0)
    return PnlMetrics(
        revenue_total=revenue_total,
        revenue_operating=float(row.get("revenue_operating") or 0),
        revenue_non_operating=float(row.get("revenue_non_operating") or 0),
        revenue_contract=float(row.get("revenue_contract") or 0),
        revenue_asset_sales=float(row.get("revenue_asset_sales") or 0),
        revenue_other_operating=float(row.get("revenue_other_operating") or 0),
        revenue_other=float(row.get("revenue_other") or 0),
        expense_total=expense_operating + expense_non_operating,
        expense_operating=expense_operating,
        expense_non_operating=expense_non_operating,
        expense_payroll=float(row.get("expense_payroll") or 0),
        expense_depreciation=float(row.get("expense_depreciation") or 0),
        expense_subcontract=float(row.get("expense_subcontract") or 0),
        expense_financial=float(row.get("expense_financial") or 0),
        operating_profit=float(row.get("revenue_operating") or 0) - expense_operating,
        profit_before_tax=revenue_total - expense_operating - expense_non_operating,
    )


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
    natures: list[ExpenseNature] = []
    seen_keys: set[str] = set()
    other_row: ExpenseNature | None = None
    lines_by_key = {line.category_key: line for line in (budget_lines or [])}
    represented_budget_keys: set[str] = set()
    for row in rows:
        title = str(row["title"])
        key, display_title = _NATURE_KEYS.get(title, ("", title))
        canonical_key = key or "misc"
        budget_line = lines_by_key.get(canonical_key)
        if budget_line:
            represented_budget_keys.add(canonical_key)
        item = ExpenseNature(
            key=canonical_key,
            title=display_title,
            current=float(row["cur_amount"] or 0),
            previous=float(row["prev_amount"] or 0),
            budget=(float(budget_line.annual_amount) * 1_000_000 * budget_factor) if budget_line and budget_factor is not None else None,
        )
        if title == "سایر":
            other_row = item
            continue
        # React keys must be unique: two unknown (or «سایر») buckets would both be "misc" otherwise.
        unique_key = item.key
        suffix = 2
        while unique_key in seen_keys:
            unique_key = f"{item.key}-{suffix}"
            suffix += 1
        seen_keys.add(unique_key)
        item.key = unique_key
        natures.append(item)
    # Empty detail_category (511001 کالای فروش‌رفته + a few unclassified rows; absent from the
    # accountant's xlsx) surfaces as «سایر»; label it honestly so it can be raised with the accountant.
    if other_row is not None:
        other_row.title = "سایر (دسته‌بندی نشده)"
        unique_key = other_row.key
        suffix = 2
        while unique_key in seen_keys:
            unique_key = f"{other_row.key}-{suffix}"
            suffix += 1
        other_row.key = unique_key
        natures.append(other_row)
    for key, line in lines_by_key.items():
        if key in represented_budget_keys:
            continue
        natures.append(
            ExpenseNature(
                key=key,
                title=line.title,
                current=0.0,
                previous=0.0,
                budget=(float(line.annual_amount) * 1_000_000 * budget_factor) if budget_factor is not None else None,
            )
        )
    return natures


def _map_sales_mix(current: PnlMetrics, previous: PnlMetrics, budget: PnlMetrics | None = None) -> list[SalesMixSlice]:
    return [
        SalesMixSlice(key="contract", title="فروش کالا و خدمات (پیمان)", current=current.revenue_contract, previous=previous.revenue_contract, budget=budget.revenue_contract if budget else None),
        SalesMixSlice(key="asset_sales", title="فروش دارایی", current=current.revenue_asset_sales, previous=previous.revenue_asset_sales, budget=budget.revenue_asset_sales if budget else None),
        SalesMixSlice(key="other_operating", title="سایر درآمدهای عملیاتی", current=current.revenue_other_operating, previous=previous.revenue_other_operating, budget=budget.revenue_other_operating if budget else None),
        SalesMixSlice(key="other", title="سایر درآمدها", current=current.revenue_other, previous=previous.revenue_other, budget=budget.revenue_other if budget else None),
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
    pnls_task, natures_task, balances_task = await asyncio.gather(
        execute_query(_pnls_sql(fiscal_year, from_month, to_month)),
        execute_query(_natures_sql(fiscal_year, from_month, to_month)),
        execute_query(_balances_sql(fiscal_year, to_month)),
    )

    pnl_rows = {row["side"]: row for row in _rows_to_dicts(pnls_task)}
    balance_rows = {row["side"]: row for row in _rows_to_dicts(balances_task)}
    current = _row_to_metrics(pnl_rows.get("current"))
    previous = _row_to_metrics(pnl_rows.get("previous"))

    balances_current = Balances(
        bank=_num(balance_rows.get("current"), "bank"),
        receivables_trade=_num(balance_rows.get("current"), "ar_trade"),
        receivables_other=_num(balance_rows.get("current"), "ar_other"),
        receivables_party=_num(balance_rows.get("current"), "ar_party"),
        payables=_num(balance_rows.get("current"), "payables"),
    )
    balances_previous = Balances(
        bank=_num(balance_rows.get("previous"), "bank"),
        receivables_trade=_num(balance_rows.get("previous"), "ar_trade"),
        receivables_other=_num(balance_rows.get("previous"), "ar_other"),
        receivables_party=_num(balance_rows.get("previous"), "ar_party"),
        payables=_num(balance_rows.get("previous"), "payables"),
    )

    cur_from, cur_to = _payroll_month_range(fiscal_year, from_month, to_month)
    prev_from, prev_to = _payroll_month_range(fiscal_year - 1, from_month, to_month)
    headcount_cur_task, headcount_prev_task = await asyncio.gather(
        execute_query(_headcount_sql(cur_from, cur_to)),
        execute_query(_headcount_sql(prev_from, prev_to)),
    )

    def _headcount(result) -> float | None:
        value = result.rows[0][0] if result.rows else None
        return float(value) if value is not None else None

    version_result = await db.execute(
        select(BudgetVersion).options(selectinload(BudgetVersion.lines))
        .where(BudgetVersion.fiscal_year == fiscal_year, BudgetVersion.status == "approved")
        .order_by(BudgetVersion.version_number.asc())
        .limit(1)
    )
    version = version_result.scalar_one_or_none()
    budget_factor: float | None = None
    budget_metrics: PnlMetrics | None = None
    if version is not None:
        annual_revenue = float(version.annual_metrics.get("revenue_operating") or 0)
        if annual_revenue > 0 and current.revenue_operating >= 0:
            budget_factor = current.revenue_operating / (annual_revenue * 1_000_000)
            budget_metrics = PnlMetrics(**{
                key: float(value or 0) * 1_000_000 * budget_factor
                for key, value in version.annual_metrics.items()
                if key in PnlMetrics.model_fields
            })

    note = ""
    if version is None:
        note = "برای این سال مالی بودجه‌ی مصوب بارگذاری نشده است؛ فقط عملکرد راهکاران نمایش داده می‌شود."
    elif budget_factor is None:
        note = "درآمد عملیاتی بودجه معتبر نیست یا عملکرد درآمد عملیاتی منفی است؛ بودجه‌ی تعدیل‌شده محاسبه نشد."
    else:
        note = f"بودجه‌ی هر قلم با ضریب تحقق درآمد عملیاتی بازه تعدیل شده است: {budget_factor:.1%}."

    budget_lines = version.lines if version else []
    budget_ratios = _build_ratios(budget_metrics, Balances()) if budget_metrics else None
    return BudgetDashboardResponse(
        fiscal_year=fiscal_year,
        from_month=from_month,
        to_month=to_month,
        period_label=period_label(fiscal_year, from_month, to_month),
        comparison_label=period_label(fiscal_year - 1, from_month, to_month),
        data_as_of=await data_freshness(),
        current=current,
        previous=previous,
        ratios_current=_build_ratios(current, balances_current),
        ratios_previous=_build_ratios(previous, balances_previous),
        balances_current=balances_current,
        balances_previous=balances_previous,
        expense_natures=_map_natures(_rows_to_dicts(natures_task), budget_lines, budget_factor),
        sales_mix=_map_sales_mix(current, previous, budget_metrics),
        average_headcount_current=_headcount(headcount_cur_task),
        average_headcount_previous=_headcount(headcount_prev_task),
        budget_factor=budget_factor,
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
