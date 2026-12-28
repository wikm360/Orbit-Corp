"""Deterministic parser for the approved company budget workbook layout.

Only explicitly identified forecast cells/sheets are read. Historical actual and prior-year
budget columns are intentionally ignored. Amounts are in million rials as labeled in the source.

The cover sheet's approval sentence («... در تاريخ 1405/06/31 به تصويب هيات مديره رسيد ...») and
the P&L forecast header («پیش بینی سال مالی منتهی به 1406/06/31») are also read, so the import
flow can auto-fill the approval date and cross-check the selected fiscal year without manual input.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

from app.core.exceptions import BadRequestError
from app.core.text_normalization import norm_key

_REQUIRED_SHEETS = {"7", "8", "9", "15", "16", "17", "18-19", "20", "25", "26", "27", "Budget"}
_TOLERANCE = Decimal("1.0")

JALALI_FISCAL_MONTHS = ("مهر", "آبان", "آذر", "دی", "بهمن", "اسفند", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور")
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
# Sheets where the board-approval sentence has been seen (cover pages of the accountant template).
_COVER_SHEETS = ("جلد", "1", "2", "3")
_APPROVAL_SENTENCE = re.compile(r"(1[34]\d{2})[/.\-](\d{1,2})[/.\-](\d{1,2})\s*به\s*تصویب")
_YEAR_END_HEADER = re.compile(r"منتهی\s+به\s+(1[34]\d{2})[/.\-](\d{1,2})[/.\-](\d{1,2})")


def _fa_text(value) -> str:
    """Persian/Arabic digits -> ASCII, Arabic letters -> Persian, so regexes match both spellings."""
    return str(value or "").translate(_DIGIT_MAP).replace("ي", "ی").replace("ك", "ک")


def _find_approval_date(wb) -> str | None:
    """The Jalali date of the «... به تصویب هیئت مدیره رسید» sentence on the cover sheets."""
    for name in _COVER_SHEETS:
        if name not in wb.sheetnames:
            continue
        ws = wb[name]
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row or 1, 80)):
            for cell in row:
                match = _APPROVAL_SENTENCE.search(_fa_text(cell.value))
                if match:
                    year, month, day = match.groups()
                    return f"{int(year):04d}/{int(month):02d}/{int(day):02d}"
    return None


def _find_budget_fiscal_year(wb) -> int | None:
    """Fiscal-year label of the workbook = latest «منتهی به YYYY/06/xx» header minus one.

    Several headers end in Shahrivar (the prior-year approved budget too), and the newest one is
    always the forecast this workbook is built for; sheet 7's P&L header is the canonical spot,
    sheet 15 the fallback. Rahkaran fiscal years always end on the last day of شهریور.
    """
    for name in ("7", "15"):
        if name not in wb.sheetnames:
            continue
        ws = wb[name]
        end_years = []
        for row in ws.iter_rows(min_row=1, max_row=10, max_col=8):
            for cell in row:
                match = _YEAR_END_HEADER.search(_fa_text(cell.value))
                if match and int(match.group(2)) == 6 and 29 <= int(match.group(3)) <= 31:
                    end_years.append(int(match.group(1)))
        if end_years:
            return max(end_years) - 1
    return None

# Workbook overhead headers -> the stable keys returned by the current dashboard API.
_OVERHEAD_KEYS = {
    "حق الزحمه پيمانکاران": ("subcontract", "پیمانکاران و حق‌الزحمه"),
    "اجاره ماشين آلات و وسائط نقليه": ("machine_rent", "اجاره ماشین‌آلات و تجهیز"),
    "قطعات ماشين آلات و وسائط نقليه": ("parts", "قطعات"),
    "لاستيک ماشين آلات و وسائط نقليه": ("tires", "لاستیک"),
    "روغن ماشين آلات و وسائط نقليه": ("oil", "روغن"),
    "فيلتر ماشين آلات و وسائط نقليه": ("filters", "فیلتر"),
    "ساير هزينه هاي تعميرات": ("repairs", "تعمیرات و نگهداری"),
    "استهلاک ماشين آلات و وسائط نقليه": ("depreciation", "استهلاک"),
    "استهلاک ساير دارائيها": ("depreciation", "استهلاک"),
    "سوخت ماشين آلات و وسائط نقليه": ("fuel", "سوخت"),
    "بيمه و عوارض": ("insurance", "بیمه و عوارض"),
    "ايمني و بهداشت": ("safety", "ایمنی و بهداشت"),
    "تعالي سازماني": ("org_excellence", "تعالی سازمانی"),
    "خوراک و پذيرايي": ("food", "خوراک و پذیرایی"),
    "حمل و نقل و انبارداري": ("transport", "حمل و نقل و انبارداری"),
    "لوازم و مواد مصرفي": ("consumables", "لوازم و مواد مصرفی"),
    "ناريه": ("wages", "ناریه"),
    "اجاره محل": ("premises_rent", "اجاره محل"),
    "هزينه هاي بانکي دسته چک ضمانت نامه چک بين بانکي": ("bank_charges", "هزینه‌های بانکی"),
    "اياب و ذهاب": ("transport", "حمل و نقل و انبارداری"),
    "ساير": ("misc", "سایر هزینه‌ها"),
}


@dataclass
class ParsedBudget:
    annual_metrics: dict[str, object]
    lines: list[dict]
    validation: dict
    approval_date: str | None = None
    budget_fiscal_year: int | None = None


def _decimal(value, *, sheet: str, cell: str) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    if isinstance(value, bool):
        raise BadRequestError(f"مقدار غیرعددی در {sheet}!{cell}")
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "").replace("٬", "")
    for fa, en in zip("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"):
        text = text.replace(fa, en)
    if text.startswith("#"):
        raise BadRequestError(f"خطای فرمول در سلول مرجع {sheet}!{cell}: {text}")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise BadRequestError(f"مقدار غیرعددی در {sheet}!{cell}") from exc


def _label(value) -> str:
    return norm_key(str(value or ""))


def _row_with_label(ws, label: str, *, column: int = 1) -> int:
    wanted = _label(label)
    for row in range(1, ws.max_row + 1):
        if _label(ws.cell(row, column).value) == wanted:
            return row
    raise BadRequestError(f"سرفصل «{label}» در شیت {ws.title} پیدا نشد")


def _amount(ws, row: int, column: int) -> Decimal:
    cell = ws.cell(row, column)
    # Read-only worksheets return EmptyCell (no `.coordinate`) for blank cells, so build the address ourselves.
    return _decimal(cell.value, sheet=ws.title, cell=f"{get_column_letter(column)}{row}")


def _sheet_amount(ws, label: str, amount_column: int = 3, *, label_column: int = 1) -> tuple[Decimal, int]:
    row = _row_with_label(ws, label, column=label_column)
    return _amount(ws, row, amount_column), row


def _add_line(lines: dict[str, dict], key: str, title: str, amount: Decimal, sheet: str, row: int | None) -> None:
    if key not in lines:
        lines[key] = {"category_key": key, "title": title, "annual_amount": Decimal("0"), "source_sheet": sheet, "source_row": row}
    lines[key]["annual_amount"] += amount
    if lines[key]["source_sheet"] != sheet:
        lines[key]["source_sheet"] = f"{lines[key]['source_sheet']},{sheet}"
        lines[key]["source_row"] = None


def _admin_nature(title: str) -> tuple[str, str]:
    text = _label(title)
    if "حقوق" in text or "دستمزد" in text:
        return "payroll", "حقوق و دستمزد"
    if "استهلاک" in text:
        return "depreciation", "استهلاک"
    if "تعميرات" in text or "تعمیرات" in text:
        return "repairs", "تعمیرات و نگهداری"
    if "سوخت" in text:
        return "fuel", "سوخت"
    if "بيمه" in text or "بیمه" in text:
        return "insurance", "بیمه و عوارض"
    if "اجاره محل" in text:
        return "premises_rent", "اجاره محل"
    if "اجاره" in text:
        return "machine_rent", "اجاره ماشین‌آلات و تجهیز"
    if "بانکي" in text or "بانکی" in text:
        return "bank_charges", "هزینه‌های بانکی"
    if "حمل" in text or "تخليه" in text or "بارگيري" in text or "اياب" in text:
        return "transport", "حمل و نقل و انبارداری"
    if "ملزومات" in text or "مصرفي" in text:
        return "consumables", "لوازم و مواد مصرفی"
    return "misc", "سایر هزینه‌ها"


def _monthly_revenue_plan(ws) -> tuple[list[Decimal], list[Decimal]]:
    """Planned operating revenue per fiscal month from sheet 9 (rows 6..31, columns مهر..شهریور = C..N).

    Every project row is a CUMULATIVE progress curve (it ends at the project's full revenue). A blank cell after
    the project started means "no further progress", so it carries the previous value; leading blanks are 0.
    The monthly plan is the difference of the cumulative totals, and the 12 months add up to the annual revenue.
    The workbook's own «جمع» row cannot be used directly: it drops finished projects' blank cells and dips.
    """
    cumulative = [Decimal("0")] * 12
    for row in range(6, 32):
        last = Decimal("0")
        for index, column in enumerate(range(3, 15)):
            if ws.cell(row, column).value not in (None, ""):
                last = _amount(ws, row, column)
            cumulative[index] += last
    monthly = [cumulative[0]] + [cumulative[i] - cumulative[i - 1] for i in range(1, 12)]
    return cumulative, monthly


def _flat_monthly_totals(ws, category: str) -> list[Decimal]:
    """The 12 monthly columns (مهر..شهریور, cumulative) of one «Material_Salary_Overload» category of sheet «Budget».

    Overhead has no monthly split anywhere else (sheet 18-19 is annual). The flat sheet carries formula errors in
    some cells; those count as zero and the caller reconciles the شهریور total with the statement sheets.
    """
    rows = ws.iter_rows(values_only=True)
    header = [_label(value) for value in next(rows, ())]
    try:
        category_column = header.index(_label("Material_Salary_Overload"))
        month_columns = [header.index(_label(JALALI_FISCAL_MONTHS[index])) for index in range(12)]
    except ValueError as exc:
        raise BadRequestError("ستون‌های ماهانهٔ شیت Budget پیدا نشد") from exc
    wanted = _label(category)
    totals = [Decimal("0")] * 12
    for row in rows:
        if len(row) <= category_column or _label(row[category_column]) != wanted:
            continue
        for index, column in enumerate(month_columns):
            value = row[column] if column < len(row) else None
            if isinstance(value, (int, float)):
                totals[index] += Decimal(str(value))
    return totals


def parse_budget_workbook(data: bytes) -> ParsedBudget:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise BadRequestError("فایل اکسل قابل خواندن نیست") from exc

    missing = _REQUIRED_SHEETS - set(wb.sheetnames)
    if missing:
        raise BadRequestError("قالب فایل بودجه پشتیبانی نمی‌شود؛ شیت‌های لازم پیدا نشد: " + ", ".join(sorted(missing)))

    approval_date = _find_approval_date(wb)
    budget_fiscal_year = _find_budget_fiscal_year(wb)

    try:
        pnl = wb["7"]
        revenue_details = wb["8"]
        monthly_revenue = wb["9"]
        cost_summary = wb["15"]
        materials = wb["16"]
        labor = wb["17"]
        overhead = wb["18-19"]
        admin = wb["25"]
        operating_other = wb["26"]
        non_operating = wb["27"]

        operating_revenue, revenue_row = _sheet_amount(pnl, "درآمد های عملیاتی")
        # data_only=True reads Excel's cached results: a workbook produced/saved without a recalculation
        # has empty formula cells, which would silently parse as an all-zero (and unusable) budget.
        if operating_revenue <= 0:
            raise BadRequestError("درآمد عملیاتی بودجه در شیت 7 صفر یا خالی است؛ فایل را در Excel باز و ذخیره کنید تا فرمول‌ها محاسبه شوند")
        revenue_details_total, revenue_details_row = _sheet_amount(revenue_details, "جمع", label_column=1)
        monthly_revenue_total = _amount(monthly_revenue, 32, 14)
        cogs, cogs_row = _sheet_amount(pnl, "بهای تمام شده درآمدهای عملیاتی")
        plan_cumulative, plan_monthly = _monthly_revenue_plan(monthly_revenue)
        if any(value < -_TOLERANCE for value in plan_monthly):
            raise BadRequestError("برنامهٔ ماهانهٔ درآمد (شیت 9) در یک ماه نزولی است")
        schedule_check = plan_cumulative[-1] - operating_revenue
        summary_cogs, summary_cogs_row = _sheet_amount(cost_summary, "جمع", label_column=1)
        materials_total = _amount(materials, 32, 14)
        labor_total = _amount(labor, 32, 14)
        overhead_total = _amount(overhead, 32, 24)

        revenue_checks = {
            "pnl_vs_detail": float(operating_revenue - revenue_details_total),
            "pnl_vs_monthly_schedule": float(operating_revenue - monthly_revenue_total),
        }
        cost_checks = {
            "pnl_vs_cost_summary": float(cogs - summary_cogs),
            "components_vs_pnl": float(cogs - materials_total - labor_total - overhead_total),
        }
        revenue_checks["schedule_cumulative_vs_pnl"] = float(schedule_check)
        errors = []
        for name, difference in {**revenue_checks, **cost_checks}.items():
            if abs(Decimal(str(difference))) > _TOLERANCE:
                errors.append(f"کنترل جمع {name} برابر صفر نیست ({difference:g})")
        if errors:
            raise BadRequestError("فایل نیاز به تطبیق مالی دارد: " + "؛ ".join(errors))

        # Forecast column C in the P&L statement (tab 7); all amounts are million rials.
        admin_expense, admin_row = _sheet_amount(pnl, "هزینه های اداری تشکیلاتی")
        other_operating_revenue, other_rev_row = _sheet_amount(pnl, "سایر درآمدهای عملیاتی")
        other_operating_expense, other_exp_row = _sheet_amount(pnl, "سایر هزینه های عملیاتی")
        operating_profit, op_profit_row = _sheet_amount(pnl, "سود عملیاتی")
        # Sheet 26 has several «جمع» rows; row 27 is specifically note 8 (financial costs).
        financial_expense, fin_exp_row = _amount(operating_other, 27, 3), 27
        non_operating_revenue, nonop_row = _sheet_amount(non_operating, "جمع", amount_column=3)
        profit_before_tax, pbt_row = _sheet_amount(pnl, "سود قبل از كسر ماليات")

        calc_operating_profit = operating_revenue + other_operating_revenue - cogs - admin_expense - other_operating_expense
        if abs(calc_operating_profit - operating_profit) > _TOLERANCE:
            raise BadRequestError("جمع سود عملیاتی با اجزای صورت سود و زیان تطبیق ندارد")

        revenue_total = operating_revenue + other_operating_revenue + non_operating_revenue
        # P&L total of all expense items (cost of revenue + admin + other operating + financial); used to
        # reconcile the nature lines below and always equals revenue_total − profit before tax.
        expense_total = revenue_total - profit_before_tax
        # The finance team's chain: operating revenue (4110) − operating cost (1117/5111/5112/6112/6113) = gross
        # profit; − admin (6213) + other operating revenue (4113) = operating profit; − financial (6211)
        # + non-operating revenue (4114) = profit before tax. Budget counterpart of "operating cost" is the
        # P&L line «بهای تمام شده درآمدهای عملیاتی»; «سایر هزینه های عملیاتی» (5110) is its own line below gross profit.
        operating_cost = cogs
        gross_profit = operating_revenue - operating_cost
        if abs((gross_profit - admin_expense + other_operating_revenue - other_operating_expense) - operating_profit) > _TOLERANCE:
            raise BadRequestError("زنجیرهٔ سود عملیاتی با صورت سود و زیان تطبیق ندارد")
        if abs((operating_profit - financial_expense + non_operating_revenue) - profit_before_tax) > _TOLERANCE:
            raise BadRequestError("سود قبل از مالیات با درآمدها و هزینه‌های مالی بودجه تطبیق ندارد")

        # Finance rule for the operating-cost BUDGET only: add up all 12 monthly columns (cumulative, taken as they
        # are) of materials (16), direct labor (17) and overhead (flat sheet), then × factor.
        flat_overhead = _flat_monthly_totals(wb["Budget"], "هزینه سربار پروژه ها")
        if abs(flat_overhead[-1] - overhead_total) > _TOLERANCE:
            raise BadRequestError("ستون‌های ماهانهٔ سربار در شیت Budget با جمع سالانهٔ شیت 18-19 تطبیق ندارد")
        expense_operating_monthly_sum = sum(
            (_amount(sheet, 32, column) for sheet in (materials, labor) for column in range(3, 15)), Decimal("0")
        ) + sum(flat_overhead, Decimal("0"))

        asset_sales = _amount(non_operating, 29, 3)
        metrics = {
            "revenue_operating": float(operating_revenue),
            "revenue_other_operating": float(other_operating_revenue),
            "revenue_non_operating": float(non_operating_revenue),
            "revenue_total": float(revenue_total),
            "revenue_contract": float(operating_revenue),
            "revenue_asset_sales": float(asset_sales),
            "revenue_other": float(non_operating_revenue - asset_sales),
            "expense_operating": float(operating_cost),
            "expense_operating_monthly_sum": float(expense_operating_monthly_sum),
            "expense_admin": float(admin_expense),
            "expense_other_operating": float(other_operating_expense),
            "expense_financial": float(financial_expense),
            "expense_non_operating": float(financial_expense),
            "expense_total": float(operating_cost + admin_expense + other_operating_expense + financial_expense),
            "expense_payroll": 0.0,
            "expense_depreciation": 0.0,
            "expense_subcontract": 0.0,
            "gross_profit": float(gross_profit),
            "operating_profit": float(operating_profit),
            "profit_before_tax": float(profit_before_tax),
            # Monthly revenue plan (million rial) for the 12 fiscal months, مهر..شهریور — see _monthly_revenue_plan.
            "monthly_revenue_plan": [float(value) for value in plan_monthly],
        }

        lines: dict[str, dict] = {}
        _add_line(lines, "materials", "مواد و مصالح", materials_total, "16", 32)
        _add_line(lines, "payroll", "حقوق و دستمزد", labor_total, "17", 32)

        overhead_headers = { _label(overhead.cell(5, col).value): col for col in range(3, 24) }
        mapped_categories: set[int] = set()
        for source_header, (key, title) in _OVERHEAD_KEYS.items():
            col = overhead_headers.get(_label(source_header))
            if col is None:
                continue
            mapped_categories.add(col)
            _add_line(lines, key, title, _amount(overhead, 32, col), "18-19", 32)

        # If a template adds a new overhead heading, keep it under «سایر» rather than silently dropping it.
        for col in range(3, 24):
            header = _label(overhead.cell(5, col).value)
            if header and col not in mapped_categories:
                _add_line(lines, "misc", "سایر هزینه‌ها", _amount(overhead, 32, col), "18-19", 32)

        # Administrative costs are annual forecast amounts in column C. Map known nature names;
        # every other administrative line is retained in the dashboard's residual bucket.
        for row in range(6, 36):
            label = str(admin.cell(row, 2).value or "").strip()
            if not label:
                continue
            amount = _amount(admin, row, 3)
            key, title = _admin_nature(label)
            _add_line(lines, key, title, amount, "25", row)

        # Financial expense details are also represented as a hidden nature (the main P&L total remains visible).
        for row in range(24, 27):
            title = str(operating_other.cell(row, 2).value or "").strip()
            amount = _amount(operating_other, row, 3)
            if title and amount:
                _add_line(lines, "loan_interest", "سود و کارمزد وام‌ها", amount, "26", row)

        # Reconcile the detailed nature budget to the P&L expense total; expose unclassified remainder explicitly.
        mapped_total = sum((entry["annual_amount"] for entry in lines.values()), Decimal("0"))
        residual = expense_total - mapped_total
        if residual < -_TOLERANCE:
            raise BadRequestError("جمع ماهیت‌های هزینه از کل هزینه‌ی صورت سود و زیان بیشتر است")
        if residual > _TOLERANCE:
            _add_line(lines, "misc", "سایر هزینه‌ها", residual, "7/15/26/27", None)

        payroll = lines.get("payroll", {}).get("annual_amount", Decimal("0"))
        depreciation = lines.get("depreciation", {}).get("annual_amount", Decimal("0"))
        subcontract = lines.get("subcontract", {}).get("annual_amount", Decimal("0"))
        metrics["expense_payroll"] = float(payroll)
        metrics["expense_depreciation"] = float(depreciation)
        metrics["expense_subcontract"] = float(subcontract)

        validation = {
            "unit": "million_rial",
            "checks": {**revenue_checks, **cost_checks, "pnl_operating_profit": float(calc_operating_profit - operating_profit)},
            "source_rows": {
                "revenue_operating": {"sheet": "7", "row": revenue_row},
                "expense_operating": {"sheet": "7", "row": cogs_row},
                "operating_profit": {"sheet": "7", "row": op_profit_row},
                "profit_before_tax": {"sheet": "7", "row": pbt_row},
                "revenue_details": {"sheet": "8", "row": revenue_details_row},
                "cost_summary": {"sheet": "15", "row": summary_cogs_row},
                "other_operating_revenue": {"sheet": "7", "row": other_rev_row},
                "admin_expense": {"sheet": "7", "row": admin_row},
                "other_operating_expense": {"sheet": "7", "row": other_exp_row},
                "financial_expense": {"sheet": "26", "row": fin_exp_row},
                "non_operating_revenue": {"sheet": "27", "row": nonop_row},
            },
        }
        wb.close()
        return ParsedBudget(
            annual_metrics=metrics, lines=list(lines.values()), validation=validation,
            approval_date=approval_date, budget_fiscal_year=budget_fiscal_year,
        )
    except BadRequestError:
        wb.close()
        raise
    except Exception as exc:
        wb.close()
        raise BadRequestError("ساختار فایل بودجه ناقص یا ناسازگار است") from exc
