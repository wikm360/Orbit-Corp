"""Rahkaran voucher-template export: one sheet, exactly the 50 columns of the sample
(`upload/سند حسابداری نمونه.xlsx`) in the same order — the template is compared
column-by-column by tests. Only the confirmed columns are ever written; every other
cell stays untouched (not even an empty string) so Rahkaran's importer sees a native
template. Text goes through the spreadsheet formula-injection guard (db_connector pattern).
"""

import io
from dataclasses import dataclass
from decimal import Decimal

from openpyxl import Workbook

from app.features.db_connector.router import _safe_cell


@dataclass
class ExportLine:
    """Flat view of one voucher line for the writer (service joins dp_rows for the jalali date)."""

    voucher_date: str
    line_no: int
    moein_code: str
    level4_code: str | None
    level5_code: str | None
    debit: Decimal
    description: str

# Header exactly as in the sample file, character by character (note the trailing
# space inside «بستانکار ارز مبنا » — kept on purpose).
VOUCHER_COLUMNS = [
    "ردیف کمکی",
    "شماره فرعی",
    "تاریخ",
    "شرح",
    "شرح به زبان دوم",
    "نمایش فیلدهای ارزی",
    "ردیف قلم",
    "کد معین",
    "حروف اختصاری ارز",
    "حروف اختصاری ارز مبنا",
    "شرح قلم",
    "شماره پیگیری",
    "تاریخ پیگیری",
    "تعداد",
    "شرح به زبان دوم قلم",
    "بدهکار",
    "بستانکار",
    "نرخ ارز",
    "نرخ تبدیل",
    "بدهکار ارزی",
    "بستانکار ارزی",
    "بدهکار ارز مبنا",
    "بستانکار ارز مبنا ",
    "سطح 4",
    "سطح 5",
    "سطح 6",
    "سطح 7",
    "سطح 8",
    "سطح 9",
    "سطح 10",
    "سطح 11",
    "سطح 12",
    "سطح 13",
    "سطح 14",
    "سطح 15",
    "سطح 16",
    "سطح 17",
    "سطح 18",
    "سطح 19",
    "سطح 20",
    "وضعیت مالیاتی",
    "نوع معامله",
    "کالا یا خدمت یا تکلیفی",
    "خرید یا فروش",
    "شماره شخص/شرکت",
    "مبلغ مالیات",
    "مبلغ عوارض",
    "ماهیت دوره",
    "مالیات غیر قابل استرداد",
    "عوارض غیر قابل استرداد",
]

_COL = {name: idx for idx, name in enumerate(VOUCHER_COLUMNS, start=1)}
assert len(VOUCHER_COLUMNS) == 50
# Every header must be unique *before* stripping too — the trailing-space column is part of the template.
assert len({c for c in VOUCHER_COLUMNS}) == 50


# «شرح» (the voucher-head description) is a fixed phrase for the whole document (accountant's
# instruction); the per-payment sentence (R9 template) lives in the «شرح قلم» column.
LINE_DESCRIPTION_TEXT = "پرداخت به حساب اشخاص طبق سند"


def _numeric(code: str | None):
    """Rahkaran's importer rejects text in numeric columns — codes that are pure digits become real
    numbers (no leading-zero codes exist in this chart: 111xxx/211xxx/25xxxx/66xxxx)."""
    if code and code.isdigit():
        return int(code)
    return code


def voucher_line_row(line: ExportLine) -> list:
    """One export row per voucher line. Filled columns (confirmed rules R1–R9 + accountant notes):
    auxiliary row = 1 (single document), jalali date from the input row, the fixed voucher-head
    description, line row 1..n, moein code, base-currency IRR, the per-payment line description
    (R9 template), debit as a real number, level 4 and level 5 — numeric columns as real numbers."""
    row = [None] * len(VOUCHER_COLUMNS)
    row[_COL["ردیف کمکی"] - 1] = 1
    row[_COL["تاریخ"] - 1] = line.voucher_date
    row[_COL["شرح"] - 1] = LINE_DESCRIPTION_TEXT
    row[_COL["ردیف قلم"] - 1] = line.line_no
    row[_COL["کد معین"] - 1] = _numeric(line.moein_code)
    row[_COL["حروف اختصاری ارز مبنا"] - 1] = "IRR"
    row[_COL["شرح قلم"] - 1] = _safe_cell(line.description)
    row[_COL["بدهکار"] - 1] = float(line.debit)
    if line.level4_code:
        row[_COL["سطح 4"] - 1] = _numeric(line.level4_code)
    if line.level5_code:
        row[_COL["سطح 5"] - 1] = _numeric(line.level5_code)
    return row


def build_voucher_xlsx(lines) -> bytes:
    """`lines` are DpVoucherLine rows joined with their dp_row (for voucher_date)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.sheet_view.rightToLeft = True
    ws.append(VOUCHER_COLUMNS)
    for line in lines:
        ws.append(voucher_line_row(line))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
