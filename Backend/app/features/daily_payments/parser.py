"""Parses the daily-payments Excel upload into plain rows — pure module, no DB, no I/O beyond openpyxl.

Real files (sheet «20 مهر») hold a label header somewhere in the first rows
(«پروژه، تاریخ، شرح پرداختی…، واریزی، هزینه» on columns G–K, data from a few rows
below) and end with a «جمع» row. Columns are located by label first; the known
G–K coordinates are only a fallback. Persian/Arabic digits, thousand separators
and stray spaces/hyphens in names are cleaned (never re-invented).
"""

import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import openpyxl

from app.core.exceptions import BadRequestError
from app.core.text_normalization import norm_key

# Cells whose stripped/normalized value matches one of these labels are the header.
_LABEL_PROJECT = "پروژه"
_LABEL_DATE = "تاریخ"
_LABEL_NAME_PREFIX = "شرح پرداختی"
_LABEL_DEPOSIT = "واریزی"
_LABEL_AMOUNT = "هزینه"
# Fallback coordinates of the real template (A=1 … K=11): پروژه، تاریخ، شرح، واریزی، هزینه.
_FALLBACK_COLUMNS = {"project": 7, "date": 8, "name": 9, "deposited": 10, "amount": 11}

_HEADER_SCAN_ROWS = 10
# Amounts differing by more than 1 rial from the sheet's own total are a mismatch warning.
_TOTAL_TOLERANCE = Decimal("1")

_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_THOUSANDS_RE = re.compile(r"[,\s]")


@dataclass
class ParsedRow:
    sheet_name: str
    row_no: int
    raw_name: str
    name_norm: str
    project_name: str
    project_name_norm: str
    voucher_date: str  # jalali yyyy/mm/dd
    amount: Decimal
    deposited: Decimal | None = None


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    input_total: Decimal = Decimal("0")
    file_total: Decimal | None = None  # value of the sheet's own جمع row, when present


def _to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def parse_amount(value) -> Decimal | None:
    """Definite numeric parse: numbers as-is, strings cleaned of thousand separators and Persian digits."""
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return Decimal(str(value))
    text = _to_text(value).translate(_PERSIAN_DIGITS).strip()
    text = _THOUSANDS_RE.sub("", text)
    if not text or not re.fullmatch(r"-?\d+(\.\d+)?", text):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _is_leap(jy: int) -> bool:
    return (25 * jy + 11) % 33 < 8  # same 33-year rule as technical_office.jalali / volume_report.jalali


def _month_length(jy: int, jm: int) -> int:
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if _is_leap(jy) else 29


def normalize_jalali_date(value) -> str | None:
    """`1405/07/20` (also `-`/`.` separators, Persian digits, 1-2 digit parts) → uniform `yyyy/mm/dd`; None if invalid."""
    text = _to_text(value).translate(_PERSIAN_DIGITS).strip().replace("-", "/").replace(".", "/").replace("\\", "/")
    parts = text.split("/")
    if len(parts) != 3:
        return None
    try:
        jy, jm, jd = (int(p) for p in parts)
    except ValueError:
        return None
    if not (1300 <= jy <= 1500 and 1 <= jm <= 12 and 1 <= jd <= _month_length(jy, jm)):
        return None
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def _find_columns(ws) -> dict[str, int] | None:
    """Label-driven column detection over the first rows; None → caller falls back to the known G–K layout."""
    columns: dict[str, int] = {}
    for row_idx, row in enumerate(ws.iter_rows(max_row=_HEADER_SCAN_ROWS, values_only=True), start=1):
        for col_idx, cell in enumerate(row, start=1):
            label = norm_key(_to_text(cell))
            if not label:
                continue
            # normalize() turns punctuation into spaces, so e.g. «شرح پرداختی های مورخه…» keeps the prefix.
            if label == _LABEL_PROJECT and "project" not in columns:
                columns["project"] = col_idx
            elif label == _LABEL_DATE and "date" not in columns:
                columns["date"] = col_idx
            elif label.startswith(_LABEL_NAME_PREFIX) and "name" not in columns:
                columns["name"] = col_idx
            elif label == _LABEL_DEPOSIT and "deposited" not in columns:
                columns["deposited"] = col_idx
            elif label == _LABEL_AMOUNT and "amount" not in columns:
                columns["amount"] = col_idx
        if len(columns) == 5:
            return columns
        # Header row found but partial: keep scanning a row or two more (merged cells split labels).
    return columns or None


def _first_data_row(ws, columns: dict[str, int]) -> int:
    header_row = 0
    for row_idx, row in enumerate(ws.iter_rows(max_row=_HEADER_SCAN_ROWS, values_only=True), start=1):
        cells = {idx: norm_key(_to_text(cell)) for idx, cell in enumerate(row, start=1)}
        if cells.get(columns["project"]) == _LABEL_PROJECT or cells.get(columns["name"], "").startswith(_LABEL_NAME_PREFIX):
            header_row = row_idx
            break
    return header_row + 1 if header_row else 1


def parse_workbook(data: bytes, max_rows: int) -> ParseResult:
    """Parse every sheet that carries data. Raises BadRequestError on unreadable/oversized files."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise BadRequestError("Invalid Excel file") from exc

    result = ParseResult()
    row_no = 0
    try:
        for ws in wb.worksheets:
            columns = _find_columns(ws) or dict(_FALLBACK_COLUMNS)
            start_row = _first_data_row(ws, columns)
            for row_idx, row_values in enumerate(ws.iter_rows(min_row=start_row, values_only=True), start=start_row):
                def cell(key: str):
                    idx = columns.get(key)
                    return row_values[idx - 1] if idx and idx <= len(row_values) else None

                raw_name = _to_text(cell("name")).strip()
                if norm_key(raw_name) == "جمع":
                    total = parse_amount(cell("amount"))
                    if total is not None:
                        result.file_total = total
                    continue

                amount = parse_amount(cell("amount"))
                if not raw_name or amount is None:
                    continue  # blank/placeholder rows are dropped silently
                voucher_date = normalize_jalali_date(cell("date"))
                if voucher_date is None:
                    raise BadRequestError(f"Invalid jalali date in sheet {ws.title!r}, row {row_idx}")

                project_name = _to_text(cell("project")).strip()
                deposited = parse_amount(cell("deposited"))
                row_no += 1
                if row_no > max_rows:
                    raise BadRequestError(f"Too many rows (limit is {max_rows})")
                result.rows.append(
                    ParsedRow(
                        sheet_name=ws.title,
                        row_no=row_no,
                        raw_name=raw_name,
                        name_norm=norm_key(raw_name),
                        project_name=project_name,
                        project_name_norm=norm_key(project_name),
                        voucher_date=voucher_date,
                        amount=amount,
                        deposited=deposited,
                    )
                )
    finally:
        wb.close()

    if not result.rows:
        raise BadRequestError("No payment rows found in the file")
    result.input_total = sum((r.amount for r in result.rows), Decimal("0"))
    return result


def total_mismatch(parsed: ParseResult) -> bool:
    """True when the sheet's own جمع row exists and disagrees with the parsed sum by more than 1 rial."""
    return parsed.file_total is not None and abs(parsed.input_total - parsed.file_total) > _TOTAL_TOLERANCE
