"""Rahkaran voucher-template export for ONE expense document: the same 50 columns as the daily-payments file (reused
verbatim — the template is compared column by column by tests there), with both sides filled.

Per line: ردیف کمکی = 1 (single document) · شماره فرعی = the ناسین document number · تاریخ = the voucher date (the LAST
invoice's date, identical on every line) · شرح = the voucher description · ردیف قلم = 1..n · کد معین · ارز مبنا = IRR ·
شرح قلم · بدهکار OR بستانکار · سطح 4 · سطح 5. Everything else stays untouched (not even an empty string).
"""

import io
from dataclasses import dataclass
from decimal import Decimal

from openpyxl import Workbook

from app.features.daily_payments.export import VOUCHER_COLUMNS, _COL, _numeric
from app.features.db_connector.router import _safe_cell


@dataclass
class ExpenseExportLine:
    voucher_date: str
    sub_number: str | None
    header: str
    line_no: int
    moein_code: str
    level4_code: str | None
    level5_code: str | None
    debit: Decimal
    credit: Decimal
    description: str


def voucher_line_row(line: ExpenseExportLine) -> list:
    row = [None] * len(VOUCHER_COLUMNS)
    row[_COL["ردیف کمکی"] - 1] = 1
    if line.sub_number:
        row[_COL["شماره فرعی"] - 1] = _numeric(line.sub_number)
    row[_COL["تاریخ"] - 1] = line.voucher_date
    row[_COL["شرح"] - 1] = _safe_cell(line.header)
    row[_COL["ردیف قلم"] - 1] = line.line_no
    row[_COL["کد معین"] - 1] = _numeric(line.moein_code)
    row[_COL["حروف اختصاری ارز مبنا"] - 1] = "IRR"
    row[_COL["شرح قلم"] - 1] = _safe_cell(line.description)
    if line.debit:
        row[_COL["بدهکار"] - 1] = float(line.debit)
    if line.credit:
        row[_COL["بستانکار"] - 1] = float(line.credit)
    if line.level4_code:
        row[_COL["سطح 4"] - 1] = _numeric(line.level4_code)
    if line.level5_code:
        row[_COL["سطح 5"] - 1] = _numeric(line.level5_code)
    return row


def build_voucher_xlsx(lines: list[ExpenseExportLine]) -> bytes:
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
