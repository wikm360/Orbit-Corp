"""Pure import parsers for the technical-office module (no DB — directly testable).

Contract/statement workbooks arrive as CSV (utf-8-sig, Persian headers, matching the
export column names so output ↔ input stay interchangeable) or XLSX. Header cells are
normalized (ZWNJ / extra spaces) before matching; **values are stored verbatim**.
"""

import ast
import csv
import io
import re
from html.parser import HTMLParser
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

from .jalali import parse_jalali_date

# Persian digits are normalized before numeric parsing (Excel exports mix them in).
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_ZWNJ = "\u200c"


def normalize_header(value: object) -> str:
    """Column keys only: ZWNJ becomes a space and whitespace is squeezed, so «صورت‌وضعیت» == «صورت وضعیت»."""
    return " ".join(str(value or "").replace(_ZWNJ, " ").split())


def normalize_text(value: object) -> str:
    return str(value).strip() if value is not None else ""


_CURRENCY_WORDS = ("ریال", "ريال", "rial", "rials")

def parse_amount(value: object) -> Decimal | None:
    """`1,234,567` / `۱٬۲۳۴` / `1234.5` / `67,406,063,782 ریال` → Decimal; None for empty; raises for garbage."""
    text = str(value or "").translate(_DIGITS).strip()
    for word in _CURRENCY_WORDS:
        text = text.replace(word, "").replace(word.title(), "")
    text = text.strip()
    if not text:
        return None
    cleaned = text.replace(",", "").replace("٬", "").replace("،", "").replace(" ", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount: {text}") from exc


def parse_bool_cell(value: object) -> bool:
    return normalize_text(value).translate(_DIGITS).lower() in ("بله", "yes", "true", "1")


def cell_date(value: object) -> datetime | None:
    """A Jalali `YYYY/MM/DD` string (or a real date/datetime cell from XLSX) → datetime; else None."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    parsed = parse_jalali_date(normalize_text(value).translate(_DIGITS))
    return datetime(parsed.year, parsed.month, parsed.day) if parsed else None


def split_period(value: object) -> tuple[str | None, str | None]:
    """«دوره» cell → (period_from, period_to).

    Office semantics: the single «دوره» value of these workbooks is the **تا تاریخ** —
    «از تاریخ» is the تا-تاریخ of the previous same-type statement (derived in the service).
    An explicit `X تا Y` range is still honored as (from, to).
    """
    text = normalize_text(value).translate(_DIGITS)
    if not text:
        return None, None
    # Legacy sheets prepend phrases such as «منتهی به» and contain occasional
    # punctuation typos like 1403/06./31. Extract the date tokens while preserving
    # their written order; two tokens mean an explicit range, one means period_to.
    dates = re.findall(r"\d{4}\s*/\s*\d{1,2}\s*\.?\s*/\s*\d{1,2}", text)
    normalized = [re.sub(r"\s+", "", item).replace(".", "") for item in dates]
    if len(normalized) >= 2:
        return normalized[0], normalized[1]
    if normalized:
        return None, normalized[0]
    return None, text


# Canonical (normalized) column keys — export headers are exactly these strings with ZWNJ restored.
CONTRACT_COLUMNS = [
    "ردیف",
    "نام پروژه",
    "استان",
    "رشته کار",
    "زمینه اجرایی",
    "شماره قرارداد",
    "تاریخ قرارداد",
    "مبلغ قرارداد",
    "کارفرما",
    "مدت پیمان (ماه)",
    "پیمانکار",
    "دستگاه نظارت",
    "کد طرح",
]
STATEMENT_COLUMNS = [
    "نام پروژه",
    "شماره قرارداد",
    "نوع صورت‌وضعیت",
    "بخش",
    "شماره صورت‌وضعیت",
    "دوره",
    "مبلغ",
    "قطعی؟",
    "تایید پیمانکار",
    "تاریخ تایید پیمانکار",
    "تایید مشاور",
    "تاریخ تایید مشاور",
    "تایید کارفرما",
    "تاریخ تایید کارفرما",
]
_STATEMENT_TYPE_ALIASES = {"وضعیت": "وضعیت", "تعدیل": "تعدیل", "مابه التفاوت": "مابه‌التفاوت"}
STATEMENT_SECTIONS = ("پسماند", "AR2", "خرید(کالا)", "اجرا", "مهندسی", "مین روبی")


@dataclass
class ContractRow:
    row: int  # source spreadsheet row number (1-based, header = row 1)
    project_name: str | None = None
    province: str | None = None
    discipline: str | None = None
    executive_field: str | None = None
    contract_no: str | None = None
    contract_date: str | None = None
    amount: Decimal | None = None
    employer: str | None = None
    duration_months: int | None = None
    contractor_company: str | None = None
    supervisor: str | None = None
    plan_code: str | None = None


@dataclass
class StatementRow:
    row: int
    project_name: str | None = None
    project_aliases: list[str] = field(default_factory=list)
    contract_no: str | None = None
    type: str | None = None  # canonical «وضعیت/تعدیل/مابه‌التفاوت»
    section: str | None = None  # blank stays blank; never guessed
    statement_no: str | None = None
    period_from: str | None = None
    period_to: str | None = None
    amount: Decimal | None = None
    is_final: bool = False
    contractor_approved: bool = False
    contractor_approved_at: datetime | None = None
    consultant_approved: bool = False
    consultant_approved_at: datetime | None = None
    employer_approved: bool = False
    employer_approved_at: datetime | None = None


@dataclass
class IncomeRow:
    row: int
    project_name: str | None = None
    contract_no: str | None = None
    type: str | None = None
    section: str | None = None
    statement_no: str | None = None
    letter_no: str | None = None
    letter_date: str | None = None
    gross: Decimal | None = None
    is_final: bool = False


@dataclass
class ParseResult:
    rows: list = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)  # {"row": n, "error": "..."}


class _HTMLTableParser(HTMLParser):
    """Collects the rows of the first <table> of an HTML page (many Iranian systems
    export their Excel files as HTML with a .xls extension)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._in_table = self._in_row = self._in_cell = False
        self._current_row: list[str] = []
        self._current_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001 (stdlib signature)
        if tag == "table" and not self._in_table:
            self._in_table = True
        elif self._in_table and tag == "tr":
            self._in_row, self._current_row = True, []
        elif self._in_row and tag in ("td", "th"):
            self._in_cell, self._current_cell = True, []

    def handle_endtag(self, tag: str) -> None:
        if tag == "table":
            self._in_table = False
        elif tag == "tr" and self._in_row:
            self.rows.append(self._current_row)
            self._in_row = False
        elif tag in ("td", "th") and self._in_cell:
            self._current_row.append(" ".join("".join(self._current_cell).split()))
            self._in_cell = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)


def _read_html_table(data: bytes | str) -> list[dict[str, object]]:
    from html import unescape
    from html.parser import HTMLParser as _HP  # re-export guard for type checkers

    text = data.decode("utf-8-sig") if isinstance(data, (bytes, bytearray)) else str(data)
    parser = _HTMLTableParser()
    parser.feed(unescape(text))
    rows = parser.rows
    if len(rows) < 2:
        return []
    header = [normalize_header(cell) for cell in rows[0]]
    return [
        {header[i]: cells[i] for i in range(min(len(header), len(cells))) if header[i]}
        for cells in rows[1:]
        if any(cell.strip() for cell in cells)
    ]


def _read_xls_rows(data: bytes) -> list[dict[str, object]]:
    import xlrd

    workbook = xlrd.open_workbook(file_contents=data)
    sheet = workbook.sheet_by_index(0)
    header: list[str] | None = None
    rows: list[dict[str, object]] = []

    def cell_text(value) -> object:
        if isinstance(value, str):
            return value
        return value  # numbers stay numeric for parse_amount

    for r in range(sheet.nrows):
        values = [cell_text(sheet.cell_value(r, c)) for c in range(sheet.ncols)]
        if header is None:
            if not any(str(v).strip() for v in values):
                continue
            header = [normalize_header(v) for v in values]
            continue
        if not any(str(v).strip() for v in values):
            continue
        rows.append({header[i]: values[i] for i in range(min(len(header), len(values))) if header[i]})
    return rows


def _read_rows(data: bytes | str, filename: str | None = None) -> list[dict[str, object]]:
    """File bytes → list of `{normalized_header: raw_value}` dicts (CSV, XLSX, real .xls or HTML-as-.xls)."""
    prefix = bytes(data[:512]) if isinstance(data, (bytes, bytearray)) else str(data)[:512].encode()
    if b"<html" in prefix.lower() or b"<table" in prefix.lower():
        return _read_html_table(data)
    if isinstance(data, (bytes, bytearray)) and bytes(data[:8]) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return _read_xls_rows(bytes(data))  # real OLE2 .xls
    is_xlsx = bool(filename and filename.lower().endswith(".xlsx")) or (
        isinstance(data, (bytes, bytearray)) and bytes(data[:2]) == b"PK"
    )
    if is_xlsx:
        workbook = load_workbook(io.BytesIO(bytes(data)), data_only=True, read_only=True)
        try:
            sheet = workbook.worksheets[0]
            iterator = sheet.iter_rows(values_only=True)
            header: list[str] | None = None
            rows: list[dict[str, object]] = []
            for values in iterator:
                if header is None:
                    if not any(v is not None for v in values):
                        continue
                    header = [normalize_header(v) for v in values]
                    continue
                if not any(v not in (None, "") for v in values):
                    continue
                rows.append({header[i]: values[i] for i in range(min(len(header), len(values))) if header[i]})
            return rows
        finally:
            workbook.close()
    text = data.decode("utf-8-sig") if isinstance(data, (bytes, bytearray)) else str(data)
    return [
        {normalize_header(k): v for k, v in row.items() if k is not None}
        for row in csv.DictReader(io.StringIO(text))
    ]


def _cell(row: dict[str, object], key: str) -> object:
    return row.get(key)


def _text(row: dict[str, object], key: str) -> str | None:
    value = normalize_text(_cell(row, key))
    return value or None


def parse_contracts_csv(data: bytes | str, filename: str | None = None) -> ParseResult:
    """Contracts workbook → ContractRows + per-row errors (invalid amounts reference the row number)."""
    result = ParseResult()
    for index, row in enumerate(_read_rows(data, filename), start=2):
        try:
            amount = parse_amount(_cell(row, "مبلغ قرارداد"))
            duration = normalize_text(_cell(row, "مدت پیمان (ماه)")).translate(_DIGITS)
            result.rows.append(
                ContractRow(
                    row=index,
                    project_name=_text(row, "نام پروژه"),
                    province=_text(row, "استان"),
                    discipline=_text(row, "رشته کار"),
                    executive_field=_text(row, "زمینه اجرایی"),
                    contract_no=_text(row, "شماره قرارداد"),
                    contract_date=_text(row, "تاریخ قرارداد"),
                    amount=amount,
                    employer=_text(row, "کارفرما"),
                    duration_months=int(duration) if duration.isdigit() else None,
                    contractor_company=_text(row, "پیمانکار"),
                    supervisor=_text(row, "دستگاه نظارت"),
                    plan_code=" ".join(normalize_text(_cell(row, "کد طرح")).splitlines()) or None,
                )
            )
        except (ValueError, TypeError) as exc:
            result.errors.append({"row": index, "error": str(exc)})
    return result


def parse_statements_csv(data: bytes | str, filename: str | None = None) -> ParseResult:
    """Statements workbook → StatementRows + per-row errors (unknown type / invalid amount)."""
    if isinstance(data, (bytes, bytearray)) and (filename or "").lower().endswith(".xlsx"):
        legacy = parse_legacy_statements_xlsx(bytes(data))
        if legacy is not None:
            return legacy
    result = ParseResult()
    for index, row in enumerate(_read_rows(data, filename), start=2):
        try:
            raw_type = normalize_text(_cell(row, "نوع صورت وضعیت")).replace(_ZWNJ, " ")
            type_name = _STATEMENT_TYPE_ALIASES.get(normalize_header(raw_type))
            if type_name is None:
                raise ValueError(f"unknown statement type: {raw_type or '—'}")
            section = normalize_text(_cell(row, "بخش")) or None
            if section and section not in STATEMENT_SECTIONS:
                raise ValueError(f"unknown statement section: {section}")
            amount = parse_amount(_cell(row, "مبلغ"))
            if amount is None:
                raise ValueError("missing amount")
            period_from, period_to = split_period(_cell(row, "دوره"))
            result.rows.append(
                StatementRow(
                    row=index,
                    project_name=_text(row, "نام پروژه"),
                    contract_no=_text(row, "شماره قرارداد"),
                    type=type_name,
                    section=section,
                    statement_no=_text(row, "شماره صورت وضعیت"),
                    period_from=period_from,
                    period_to=period_to,
                    amount=amount,
                    is_final=parse_bool_cell(_cell(row, "قطعی؟")),
                    contractor_approved=parse_bool_cell(_cell(row, "تایید پیمانکار")),
                    contractor_approved_at=cell_date(_cell(row, "تاریخ تایید پیمانکار")) if parse_bool_cell(_cell(row, "تایید پیمانکار")) else None,
                    consultant_approved=parse_bool_cell(_cell(row, "تایید مشاور")),
                    consultant_approved_at=cell_date(_cell(row, "تاریخ تایید مشاور")) if parse_bool_cell(_cell(row, "تایید مشاور")) else None,
                    employer_approved=parse_bool_cell(_cell(row, "تایید کارفرما")),
                    employer_approved_at=cell_date(_cell(row, "تاریخ تایید کارفرما")) if parse_bool_cell(_cell(row, "تایید کارفرما")) else None,
                )
            )
        except (ValueError, TypeError) as exc:
            result.errors.append({"row": index, "error": str(exc)})
    return result


def _legacy_formula_value(sheet, coordinate: str, cache: dict[str, Decimal], active: set[str]) -> Decimal:
    """Evaluate the arithmetic and cell-reference formulas used by the legacy workbook."""
    if coordinate in cache:
        return cache[coordinate]
    if coordinate in active:
        raise ValueError(f"circular formula at {coordinate}")
    active.add(coordinate)
    value = sheet[coordinate].value
    if isinstance(value, (int, float, Decimal)):
        result = Decimal(str(value))
    elif isinstance(value, str) and value.startswith("="):
        expression = value[1:]
        refs = set(re.findall(r"\$?[A-Z]{1,3}\$?\d+", expression))
        for ref in sorted(refs, key=len, reverse=True):
            normalized = ref.replace("$", "")
            replacement = str(_legacy_formula_value(sheet, normalized, cache, active))
            expression = re.sub(rf"(?<![A-Z0-9_]){re.escape(ref)}(?![A-Z0-9_])", replacement, expression)
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ValueError(f"unsupported formula at {coordinate}") from exc

        def evaluate(node):
            if isinstance(node, ast.Expression):
                return evaluate(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return Decimal(str(node.value))
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                left, right = evaluate(node.left), evaluate(node.right)
                return {ast.Add: lambda: left + right, ast.Sub: lambda: left - right,
                        ast.Mult: lambda: left * right, ast.Div: lambda: left / right}[type(node.op)]()
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = evaluate(node.operand)
                return value if isinstance(node.op, ast.UAdd) else -value
            raise ValueError(f"unsupported formula at {coordinate}")

        result = evaluate(tree)
    else:
        parsed = parse_amount(value)
        if parsed is None:
            raise ValueError(f"empty formula reference {coordinate}")
        result = parsed
    active.remove(coordinate)
    cache[coordinate] = result
    return result


def parse_legacy_statements_xlsx(data: bytes) -> ParseResult | None:
    """Parse the old project-per-sheet workbook with three horizontal type blocks.

    Returns None when the workbook does not have the legacy layout, allowing the regular
    header-based XLSX parser to handle it.
    """
    workbook = load_workbook(io.BytesIO(data), data_only=False, read_only=False)
    result = ParseResult()
    recognized = False
    try:
        for sheet in workbook.worksheets:
            type_by_block: dict[int, str] = {}
            for block, col in enumerate((1, 4, 7)):
                raw_type = normalize_header(sheet.cell(2, col).value).replace(" ", "")
                if raw_type == "وضعیت":
                    type_by_block[block] = "وضعیت"
                elif raw_type == "تعدیل":
                    type_by_block[block] = "تعدیل"
                elif raw_type in ("مابهالتفاوت", "مابه‌التفاوت"):
                    type_by_block[block] = "مابه‌التفاوت"
            if not type_by_block:
                continue
            recognized = True
            # The workbook convention identifies a project by its tab name; A1 is a
            # descriptive title and can differ (or be abbreviated) from the project key.
            project_name = sheet.title.strip() or normalize_text(sheet["A1"].value)
            project_aliases = list(dict.fromkeys(
                name for name in (project_name, normalize_text(sheet["A1"].value)) if name
            ))
            for block, base_col in enumerate((1, 4, 7)):
                type_name = type_by_block.get(block)
                if not type_name:
                    continue
                cumulative_before: Decimal | None = None
                # Each record occupies a fixed three-row group: number, period, amount.
                for number_row in range(4, sheet.max_row - 1, 3):
                    role_values = [sheet.cell(number_row, c).value for c in range(base_col, base_col + 3)]
                    numbers = []
                    final_marker = False
                    for value in role_values:
                        text = normalize_text(value).translate(_DIGITS)
                        if "قطعی" in text:
                            final_marker = True
                        if isinstance(value, (int, float, Decimal)) and float(value).is_integer() and abs(float(value)) < 10000:
                            numbers.append(str(int(value)))
                        elif text.isdigit() and len(text) <= 4:
                            numbers.append(text)
                    # The number is recorded in exactly one of the three reviewer columns.
                    if len(numbers) != 1:
                        continue
                    period_raw = sheet.cell(number_row + 1, base_col).value
                    amount_cell = sheet.cell(number_row + 2, base_col)
                    if period_raw in (None, "") and amount_cell.value in (None, ""):
                        continue
                    try:
                        cumulative = _legacy_formula_value(sheet, amount_cell.coordinate, {}, set())
                        amount = cumulative if cumulative_before is None else cumulative - cumulative_before
                        # Even when the date is missing, this cumulative value is still the
                        # baseline for the next statement's delta.
                        cumulative_before = cumulative
                        period_from, period_to = split_period(period_raw)
                        result.rows.append(StatementRow(
                            row=number_row,
                            project_name=project_name,
                            project_aliases=project_aliases,
                            type=type_name,
                            statement_no=numbers[0],
                            period_from=period_from,
                            period_to=period_to,
                            amount=amount,
                            is_final=final_marker,
                        ))
                    except (ValueError, TypeError, ArithmeticError) as exc:
                        result.errors.append({"row": number_row, "sheet": sheet.title,
                                              "cell": amount_cell.coordinate, "error": str(exc)})
        return result if recognized else None
    finally:
        workbook.close()


# Accepted header spellings per logical field — the company's own weekly export uses
# short headers («پروژه», «نوع», «شماره», «ناخالص», «گردش کار»), our template the long ones.
INCOME_IMPORT_KEYS: dict[str, tuple[str, ...]] = {
    "project": ("نام پروژه", "پروژه"),
    "contract": ("شماره قرارداد",),
    "type": ("نوع صورت وضعیت", "نوع"),
    "section": ("بخش",),
    "statement_no": ("شماره صورت وضعیت", "شماره"),
    "letter_no": ("شماره نامه",),
    "letter_date": ("تاریخ نامه",),
    "gross": ("مبلغ ناخالص", "ناخالص"),
    "workflow": ("وضعیت نهایی", "گردش کار", "وضعیت"),
}


def _cell_any(row: dict[str, object], keys: tuple[str, ...]) -> object:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _text_any(row: dict[str, object], keys: tuple[str, ...]) -> str | None:
    value = normalize_text(_cell_any(row, keys))
    return value or None


def parse_incomes_csv(data: bytes | str, filename: str | None = None) -> ParseResult:
    """Income workbook (CSV / XLSX / real .xls / HTML-as-.xls) → IncomeRows + per-row errors.

    Matches the statement-level identity «پروژه + نوع + شماره»; the company's own weekly
    income exports carry «ناخالص / گردش کار» columns, so both header spellings are accepted.
    """
    result = ParseResult()
    for index, row in enumerate(_read_rows(data, filename), start=2):
        try:
            raw_type = normalize_text(_cell_any(row, INCOME_IMPORT_KEYS["type"])).replace(_ZWNJ, " ")
            type_name = _STATEMENT_TYPE_ALIASES.get(normalize_header(raw_type))
            if type_name is None:
                raise ValueError(f"unknown statement type: {raw_type or '—'}")
            section = _text_any(row, INCOME_IMPORT_KEYS["section"])
            if section and section not in STATEMENT_SECTIONS:
                raise ValueError(f"unknown statement section: {section}")
            statement_no = _text_any(row, INCOME_IMPORT_KEYS["statement_no"])
            if not statement_no:
                raise ValueError("missing statement number")
            gross = parse_amount(_cell_any(row, INCOME_IMPORT_KEYS["gross"]))
            if gross is None:
                raise ValueError("missing gross amount")
            workflow_text = normalize_text(_cell_any(row, INCOME_IMPORT_KEYS["workflow"]))
            result.rows.append(
                IncomeRow(
                    row=index,
                    project_name=_text_any(row, INCOME_IMPORT_KEYS["project"]),
                    contract_no=_text_any(row, INCOME_IMPORT_KEYS["contract"]),
                    type=type_name,
                    section=section,
                    statement_no=statement_no,
                    letter_no=_text_any(row, INCOME_IMPORT_KEYS["letter_no"]),
                    letter_date=_text_any(row, INCOME_IMPORT_KEYS["letter_date"]),
                    gross=gross,
                    is_final="تایید" in workflow_text or "تأیید" in workflow_text,
                )
            )
        except (ValueError, TypeError) as exc:
            result.errors.append({"row": index, "error": str(exc)})
    return result
