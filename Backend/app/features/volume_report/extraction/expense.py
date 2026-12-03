"""Weekly expense sheets ("گزارش هزینه پروژه …"): per-machine hours & costs, subcontractors, materials,
site labor (headcount + cost), running costs, and the month / project-to-date / fiscal-year-to-date totals.

Pure (no DB, no model), opt-in via `settings.vr_analytics_enabled`: the quantity pipeline never calls it, and a
failure here must only become a warning on the file — never a failed report. Layouts drift between companies and
over time («هرینه» misspelling in sheet names, "نام و کد دستگاه" merged into one column, status columns missing,
side-by-side blocks of other projects), so every column is found by its header label, never by position, and
side-by-side foreign blocks are fenced out by scanning only the main block's column span.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.features.volume_report.extraction.normalize import light_clean, normalize_text, parse_amount, parse_quantity

_TITLE_WORDS = ("گزارش هزینه", "گزارش هرینه")  # the misspelling is real (سهراب/چنگوله workbooks)
_MACHINE_HEADER_NEEDS = ("ساعت کل کارکرد", "هزینه کل")
# Labels are compared against normalize_text() output (parentheses and ZWNJ stripped), so normalize them here too.
_STOP_WORDS = tuple(normalize_text(w) for w in ("جمع (ریال)", "جمع کل هزینه", "تهیه اقلام مصرفی", "مجموع", "هزینه منابع انسانی", "هزینه جاری کارگاه"))
# A numbered section label ("2 - هزینه پیمانکاران جزء"). Machine codes ("22-736") must NOT match, hence the word.
_SECTION_RE = re.compile(r"(?:^|\s)\d\s*-\s*(?:هزینه|خرید)")
_TOTAL_LABELS = tuple(
    (key, normalize_text(label))
    for key, label in (
        ("month", "جمع کل هزینه‌ها ماه"),
        ("project_to_date", "از ابتدای پروژه"),
        ("year_to_date", "از ابتدای سال مالی"),
    )
)
_MAX_LABOR_LOOKAHEAD = 8
_MAX_ITEM_SECTION_ROWS = 40


@dataclass
class ExpenseMachineRow:
    row_no: int
    name: str
    code: str | None
    statuses: dict[str, Decimal | None] = field(default_factory=dict)  # active/ready/broken/no_driver/no_fuel
    hours: Decimal | None = None
    unit_rate: Decimal | None = None
    cost: Decimal | None = None
    description: str | None = None


@dataclass
class ExpenseItemRow:
    row_no: int
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    cost: Decimal | None


@dataclass
class ExpenseSection:
    kind: str  # machine | subcontractor | material | consumable | running
    machines: list[ExpenseMachineRow] = field(default_factory=list)
    items: list[ExpenseItemRow] = field(default_factory=list)
    total: Decimal | None = None
    # Rows dropped by the readability gate (audit A4): flattened PDF rows carry a merged name/code but no
    # hours/rate/cost and no status — storing them would look like valid data while saying nothing.
    unreadable_rows: int = 0


@dataclass
class ParsedExpense:
    sheet_name: str
    site_name: str | None
    site_name_norm: str
    labor_headcount: Decimal | None = None
    labor_cost: Decimal | None = None
    totals: dict[str, Decimal | None] = field(default_factory=dict)  # month/project_to_date/year_to_date
    sections: list[ExpenseSection] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)


def _cell(row: list[Any], col: int) -> Any:
    return row[col] if 0 <= col < len(row) else None


def _text(value: Any) -> str:
    return normalize_text(value) if isinstance(value, str) else ("" if value is None else normalize_text(str(value)))


def _find_label(row: list[Any], *words: str, start: int = 0, end: int | None = None) -> int | None:
    """First column whose normalized text contains ALL of `words` (order-free)."""
    span = range(start, len(row) if end is None else min(end, len(row)))
    for col in span:
        text = _text(row[col])
        if text and all(w in text for w in words):
            return col
    return None


def _row_numbers(row: list[Any], after: int = -1) -> list[tuple[int, Decimal]]:
    """Money cells after `after` (totals / labor / grand-total lines): currency-glued cells count too (A6)."""
    found = []
    for col in range(after + 1, len(row)):
        number = parse_amount(row[col])
        if number is not None:
            found.append((col, number))
    return found


def _section_kind(text: str) -> str | None:
    if "اقلام مصرفی" in text:
        return "consumable"
    if "جاری کارگاه" in text:
        return "running"
    if "مواد" in text or "مصالح" in text or "خرید" in text:
        return "material"
    if "پیمانکار" in text:
        return "subcontractor"
    return None


def _title_site(rows: list[list[Any]]) -> str | None:
    for row in rows[:5]:
        for cell in row:
            if not isinstance(cell, str):
                continue
            text = normalize_text(cell)
            if not any(w in text for w in _TITLE_WORDS):
                continue
            quoted = re.search(r"[«\"]([^»\"]+)[»\"]", text)
            if quoted:
                return quoted.group(1).strip()
            after = re.split(r"پروژه", text, maxsplit=1)
            if len(after) == 2 and after[1].strip():
                return after[1].strip(" \"«»-–")
            return None
    return None


def _machine_section(rows: list[list[Any]]) -> ExpenseSection | None:
    header_index = None
    cols: dict[str, int] = {}
    for index, row in enumerate(rows):
        # the two markers live in separate cells of the same header row
        if _find_label(row, _MACHINE_HEADER_NEEDS[0]) is not None and _find_label(row, _MACHINE_HEADER_NEEDS[1]) is not None:
            header_index = index
            for key, *words in (
                ("name", "نام"), ("code", "کد دستگاه"), ("active", "فعال"), ("ready", "آماده"),
                ("broken", "خراب"), ("no_driver", "نبود راننده"), ("no_fuel", "نبود سوخت"),
                ("qty", "حجم کار"), ("hours", "ساعت کل"), ("rate", "قیمت واحد"),
                ("cost", "هزینه کل"), ("desc", "شرح کار"),
            ):
                col = _find_label(row, *words)
                if col is not None:
                    cols[key] = col
            break
    if header_index is None or "name" not in cols or ("hours" not in cols and "cost" not in cols):
        return None
    section = ExpenseSection(kind="machine")
    last_col = max(cols.values())
    for index in range(header_index + 1, min(header_index + 60, len(rows))):
        row = rows[index]
        first = _text(_cell(row, cols.get("name", 0)))
        joined = " ".join(_text(c) for c in row[: last_col + 1])
        if any(stop in joined for stop in _STOP_WORDS) or _SECTION_RE.search(joined):
            # capture only a pure جمع/مجموع line — "جمع کل هزینه‌ها …" grand totals belong to the sheet, not this block
            if "جمع ریال" in joined or "مجموع" in joined:
                total = parse_amount(_cell(row, cols["cost"])) if "cost" in cols else None
                if total is None:
                    numbers = _row_numbers(row, after=last_col)
                    total = numbers[0][1] if numbers else None
                section.total = total
            break
        if not first:
            continue
        # machine codes ("22-736", "16-13-62") keep their hyphens: light_clean, not normalize_text
        code = (light_clean(_cell(row, cols["code"])).strip() or None) if "code" in cols else None
        machine = ExpenseMachineRow(row_no=index + 1, name=first, code=code)
        for key in ("active", "ready", "broken", "no_driver", "no_fuel"):
            if key in cols:
                machine.statuses[key] = parse_quantity(_cell(row, cols[key]))
        if "hours" in cols:
            machine.hours = parse_quantity(_cell(row, cols["hours"]))
        if "rate" in cols:
            machine.unit_rate = parse_amount(_cell(row, cols["rate"]))
        if "cost" in cols:
            machine.cost = parse_amount(_cell(row, cols["cost"]))
        if "desc" in cols:
            machine.description = _text(_cell(row, cols["desc"])) or None
        if machine.hours is None and machine.unit_rate is None and machine.cost is None and not any(
            v is not None for v in machine.statuses.values()
        ):
            # Flattened PDF row (audit A4): a merged name/code with no number anywhere — drop it instead of
            # storing a machine that looks read but says nothing.
            section.unreadable_rows += 1
            continue
        section.machines.append(machine)
    return section


def _item_sections(rows: list[list[Any]], start: int) -> list[ExpenseSection]:
    """Item blocks (materials / consumables / running costs): a شرح|مقدار|قیمت header, rows until a جمع/مجموع line.
    The section's kind comes from the nearest numbered/labelled title seen before the header (the header row itself
    carries none). Subcontractor blocks have no such header in most files — deliberately out of scope for now."""
    sections: list[ExpenseSection] = []
    pending_kind: str | None = None
    index = start
    while index < len(rows) and len(sections) < 6:
        row = rows[index]
        for cell in row:
            if isinstance(cell, str):
                kind = _section_kind(_text(cell))
                if kind in ("consumable", "running", "material"):
                    pending_kind = kind
                    break
        header = _find_label(row, "مقدار") is not None and _find_label(row, "قیمت واحد") is not None
        if header:
            desc_col = _find_label(row, "شرح")
            qty_col = _find_label(row, "مقدار")
            price_col = _find_label(row, "قیمت واحد")
            total_col = _find_label(row, "قیمت کل")
            section = ExpenseSection(kind=pending_kind or "consumable")
            pending_kind = None
            end = min(index + 1 + _MAX_ITEM_SECTION_ROWS, len(rows))
            for inner in range(index + 1, end):
                inner_row = rows[inner]
                joined = " ".join(_text(c) for c in inner_row[: (total_col or 0) + 1])
                if any(stop in joined for stop in _STOP_WORDS):
                    if "جمع ریال" in joined or "مجموع" in joined:
                        numbers = _row_numbers(inner_row, after=(total_col or 0) - 1)
                        if numbers:
                            section.total = numbers[-1][1]
                    break
                desc = _text(_cell(inner_row, desc_col)) if desc_col is not None else ""
                if not desc:
                    continue
                section.items.append(ExpenseItemRow(
                    row_no=inner + 1, description=desc,
                    quantity=parse_quantity(_cell(inner_row, qty_col)) if qty_col is not None else None,
                    unit_price=parse_amount(_cell(inner_row, price_col)) if price_col is not None else None,
                    cost=parse_amount(_cell(inner_row, total_col)) if total_col is not None else None,
                ))
            sections.append(section)
            index = inner
            continue
        index += 1
    return sections


def _labor(rows: list[list[Any]]) -> tuple[Decimal | None, Decimal | None]:
    """("4- هزینه منابع انسانی"): a تعداد نفرات header followed by one numeric row; else the جمع under the label."""
    for index, row in enumerate(rows):
        if _find_label(row, "منابع انسانی") is None:
            continue
        for inner in range(index, min(index + _MAX_LABOR_LOOKAHEAD, len(rows))):
            headcount_col = _find_label(rows[inner], "تعداد نفرات")
            if headcount_col is not None:
                for value_row in rows[inner + 1: inner + 4]:
                    numbers = _row_numbers(value_row, after=headcount_col - 1)
                    if len(numbers) >= 2:
                        return numbers[0][1], numbers[1][1]
                    if len(numbers) == 1:
                        return None, numbers[0][1]
        for inner in range(index + 1, min(index + _MAX_LABOR_LOOKAHEAD, len(rows))):
            joined = " ".join(_text(c) for c in rows[inner])
            if "جمع ریال" in joined:
                numbers = _row_numbers(rows[inner])
                if numbers:
                    return None, numbers[-1][1]
    return None, None


def _totals(rows: list[list[Any]]) -> dict[str, Decimal | None]:
    found: dict[str, Decimal | None] = {"month": None, "project_to_date": None, "year_to_date": None}
    for row in rows:
        for key, label in _TOTAL_LABELS:
            if found[key] is not None:
                continue
            col = _find_label(row, label)
            if col is None:
                continue
            numbers = _row_numbers(row, after=col)
            if numbers:
                found[key] = numbers[0][1]  # first number after the label: side-by-side foreign blocks stay out
    return found


def parse_expense_sheet(sheet_name: str, rows: list[list[Any]]) -> ParsedExpense | None:
    """Returns None for anything that is not an expense sheet (cheap check first, so the opt-in pass may probe every
    visible sheet: the misspelled «هرینه …» names classify as plain "other" today)."""
    joined = " ".join(_text(c) for row in rows[:6] for c in row if c is not None)
    named = any(w in normalize_text(sheet_name) for w in ("هزینه", "هرینه"))
    if not named and not any(w in joined for w in _TITLE_WORDS):
        return None
    title_site = _title_site(rows)
    parsed = ParsedExpense(
        sheet_name=sheet_name,
        site_name=title_site,
        site_name_norm=normalize_text(title_site or ""),
    )
    machines = _machine_section(rows)
    if machines is None:
        # Detected as an expense sheet but no readable machine table: the caller keeps the sheet unusued either way
        # (a named sheet carries the warning, a content-detected one is simply not an expense table at all).
        if named or title_site is not None:
            parsed.warnings.append({"code": "expense_layout_unknown"})
            return parsed
        return None
    parsed.sections.append(machines)
    if machines.unreadable_rows:
        parsed.warnings.append({"code": "expense_machine_rows_unreadable", "count": machines.unreadable_rows})
    after_machines = machines.machines[-1].row_no if machines.machines else 0
    for section in _item_sections(rows, after_machines):
        parsed.sections.append(section)
    parsed.labor_headcount, parsed.labor_cost = _labor(rows)
    parsed.totals = _totals(rows)
    if parsed.totals.get("month") is None:
        parsed.warnings.append({"code": "expense_month_total_missing"})
    return parsed
