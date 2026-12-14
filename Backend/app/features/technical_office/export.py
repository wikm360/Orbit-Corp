"""CSV/XLSX export builders for the technical-office module.

Column headers are Persian and identical to the import template columns, so an
exported file can be re-imported without edits. CSV carries a utf-8 BOM (Excel
FA compatibility); XLSX sheets are right-to-left with a bold frozen header row
and a formula-injection guard, mirroring `volume_report.export`.
"""

import csv
import io
from decimal import Decimal

from .extraction import CONTRACT_COLUMNS, STATEMENT_COLUMNS
from .jalali import jalali_datetime

INCOME_COLUMNS = [
    "نام پروژه",
    "شماره قرارداد",
    "پیمانکار",
    "نوع صورت‌وضعیت",
    "بخش",
    "شماره صورت‌وضعیت",
    "از تاریخ",
    "تا تاریخ",
    "شماره نامه",
    "تاریخ نامه",
    "مبلغ ناخالص",
    "نرخ بیمه (٪)",
    "مبلغ بیمه",
    "نرخ حسن انجام کار (٪)",
    "مبلغ حسن انجام کار",
    "نرخ حسن انجام تعهدات (٪)",
    "مبلغ حسن انجام تعهدات",
    "کسر پیش‌دریافت",
    "مبلغ خالص پرداخته",
    "نرخ مالیات بر ارزش افزوده (٪)",
    "مبلغ مالیات بر ارزش افزوده",
    "مبلغ خالص بستانکاری (دریافتی)",
    "جمع ناخالص قبل از این دوره",
    "جمع ناخالص تا این دوره",
    "وضعیت نهایی",
]

TEMPLATE_GUIDE_ROW = {
    "ردیف": "1",
    "نام پروژه": "نمونه: بم - زاهدان - میرجاوه قطعه 3-ب",
    "استان": "کرمان",
    "رشته کار": "راه و ترابری",
    "زمینه اجرایی": "راه اصلی و بزرگراه",
    "شماره قرارداد": "15487",
    "تاریخ قرارداد": "1391/05/24",
    "مبلغ قرارداد": "187845000000",
    "کارفرما": "راه و شهرسازی",
    "مدت پیمان (ماه)": "12",
    "پیمانکار": "شرکت محورگستر شرق",
    "دستگاه نظارت": "مهندسین مشاور طرح و توسعه",
    "کد طرح": "1303016062",
    "نوع صورت‌وضعیت": "وضعیت | تعدیل | مابه‌التفاوت",
    "شماره صورت‌وضعیت": "1",
    "دوره": "1402/11/15",
    "مبلغ": "67406063782",
    "قطعی؟": "بله | خیر",
    "تایید پیمانکار": "بله",
    "تاریخ تایید پیمانکار": "1402/11/20",
    "تایید مشاور": "بله",
    "تاریخ تایید مشاور": "1402/11/20",
    "تایید کارفرما": "بله",
    "تاریخ تایید کارفرما": "1402/11/20",
}


def safe_cell(value):
    """Text starting with = + - @ would be a formula in Excel; store it as text. (Numbers pass through.)"""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def build_csv(columns: list[str], rows: list[list]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    writer.writerows([[safe_cell(v) for v in row] for row in rows])
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def build_xlsx(sheet_title: str, columns: list[str], rows: list[list]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.sheet_view.rightToLeft = True
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="163B48")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in rows:
        ws.append([safe_cell(v) for v in row])
    ws.freeze_panes = "A2"
    for idx, name in enumerate(columns, start=1):
        sample = [len(str(r[idx - 1])) for r in rows[:200] if idx - 1 < len(r) and r[idx - 1] is not None]
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = min(max([len(name)] + sample) + 3, 60)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# Minimal income-import template: identity columns + gross; deductions are recomputed server-side.
INCOME_IMPORT_COLUMNS = [
    "نام پروژه",
    "شماره قرارداد",
    "نوع صورت‌وضعیت",
    "شماره صورت‌وضعیت",
    "شماره نامه",
    "تاریخ نامه",
    "مبلغ ناخالص",
    "وضعیت نهایی",
]

INCOME_TEMPLATE_GUIDE = {
    "نام پروژه": "بم - زاهدان - میرجاوه قطعه 3-ب",
    "شماره قرارداد": "15487 (اختیاری)",
    "نوع صورت‌وضعیت": "وضعیت | تعدیل | مابه‌التفاوت",
    "شماره صورت‌وضعیت": "قطعی",
    "شماره نامه": "1405-د-056",
    "تاریخ نامه": "1405/09/08",
    "مبلغ ناخالص": "67406063782",
    "وضعیت نهایی": "تأیید نهایی | پیش‌نویس",
}


def template_csv(kind: str) -> bytes:
    columns, guide = _template_columns(kind)
    return build_csv(columns, [[guide.get(c, "") for c in columns]])


def template_xlsx(kind: str) -> bytes:
    columns, guide = _template_columns(kind)
    title = "قراردادها" if kind == "contracts" else "صورت‌وضعیت‌ها"
    return build_xlsx(title, columns, [[guide.get(c, "") for c in columns]])


def _template_columns(kind: str) -> tuple[list[str], dict[str, str]]:
    if kind == "contracts":
        return CONTRACT_COLUMNS, TEMPLATE_GUIDE_ROW
    if kind == "incomes":
        return INCOME_IMPORT_COLUMNS, INCOME_TEMPLATE_GUIDE
    return STATEMENT_COLUMNS, TEMPLATE_GUIDE_ROW


def fmt_amount(value) -> str:
    """Money cell: whole rials without decimal noise, plain digits (re-parsable by the importer)."""
    if value is None:
        return ""
    amount = Decimal(str(value))
    if amount == amount.to_integral_value():
        return str(int(amount))
    return f"{amount:f}"


def fmt_datetime(value) -> str:
    """Approval timestamps → shamsi `YYYY/MM/DD` (empty when absent)."""
    if value is None:
        return ""
    return jalali_datetime(value)
