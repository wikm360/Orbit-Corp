"""Unit prices of the coefficient-layout income sheets (rows with «قیمت واحد», «ضریب بالاسری», «کل با اعمال ضرایب»).

The quantity pipeline deliberately ignores money; this opt-in pass reads it into a separate table keyed by
(report_file, sheet, row_no) so a wrong price can never change what the quantities say. Only the coefficient
layout engages: the plain "کد حجم واحد قیمت" layout stays untouched for now.
"""

from dataclasses import dataclass, field
from typing import Any

from app.features.volume_report.extraction.normalize import normalize_text, parse_amount, parse_quantity


@dataclass
class LinePriceRow:
    row_no: int
    description: str
    kind: str  # quantity | lump ("مقطوع" rows carry the lump sum in the price column)
    unit_price: Any = None
    base_total: Any = None
    adjusted_total: Any = None
    # The row's own text/quantity (A2): a price whose quantity line is absent still shows what it prices.
    unit: str | None = None
    quantity: Any = None


@dataclass
class ParsedLinePrices:
    sheet_name: str
    rows: list[LinePriceRow] = field(default_factory=list)


def _text(value: Any) -> str:
    return normalize_text(value) if isinstance(value, str) else ("" if value is None else normalize_text(str(value)))


def _texty(value: str) -> bool:
    """True when the value carries letters (the real activity text), False for pure account/row codes («10101»)."""
    return any(ch.isalpha() for ch in value)


def parse_line_prices(sheet_name: str, rows: list[list[Any]]) -> ParsedLinePrices | None:
    """None for layouts without the coefficient header (most PDF pages): then nothing is stored, nothing changes."""
    header_index = None
    desc_cols: list[int] = []
    price_col = base_col = adjusted_col = state_col = unit_col = qty_col = None
    for index, row in enumerate(rows[:12]):
        joined = " ".join(_text(c) for c in row)
        if "قیمت واحد" not in joined:
            continue
        if not any(marker in joined for marker in ("ضریب بالاسری", "کل با اعمال ضرایب", "ضریب تعدیل")):
            return None  # a priced plain layout: deliberately out of scope for now
        for col, cell in enumerate(row):
            text = _text(cell)
            if not text:
                continue
            if text in ("شرح", "فعالیت"):
                desc_cols.append(col)  # the real files put the text in one or the other, row by row
            elif state_col is None and "درصد" in text and "حجم" in text:
                state_col = col
            elif qty_col is None and text == "حجم":
                qty_col = col  # exact «حجم», never the «درصد حجم» state column
            elif unit_col is None and text == "واحد":
                unit_col = col
            elif price_col is None and "قیمت واحد" in text:
                price_col = col
            elif base_col is None and text == "کل":
                base_col = col
            elif adjusted_col is None and "کل با اعمال ضرایب" in text:
                adjusted_col = col
        if price_col is not None:
            header_index = index
            break
    if header_index is None or not desc_cols:
        return None
    parsed = ParsedLinePrices(sheet_name=sheet_name)
    for index in range(header_index + 1, len(rows)):
        row = rows[index]
        first = _text(row[0]) if row else ""
        if first.startswith("جمع"):
            break
        candidates = [_text(row[c]) for c in desc_cols if c < len(row) and _text(row[c])]
        # «شرح» holds an account code in some layouts («درآمدخاش», «درآمد موته») while the text sits in «فعالیت»:
        # prefer a value with letters; keep a numeric one only when no column carries text (audit A3).
        description = next((v for v in candidates if _texty(v)), candidates[0] if candidates else "")
        if not description:
            continue
        kind = "lump" if any(_text(c) == "مقطوع" for c in row) else "quantity"
        unit = _text(row[unit_col]) if unit_col is not None and unit_col < len(row) else None
        quantity = parse_quantity(row[qty_col]) if qty_col is not None and qty_col < len(row) else None
        if kind == "lump":
            # A "مقطوع" row leaves the unit cell empty, so every later cell shifts left by one: the lump sum sits
            # in the واحد column and the price/base columns hold the coefficients. Only the sum is trustworthy.
            lump = parse_amount(row[unit_col]) if unit_col is not None and unit_col < len(row) else None
            parsed.rows.append(LinePriceRow(
                row_no=index + 1, description=description, kind="lump", unit_price=lump,
            ))
            continue
        parsed.rows.append(LinePriceRow(
            row_no=index + 1,
            description=description,
            kind=kind,
            unit_price=parse_amount(row[price_col]) if price_col is not None and price_col < len(row) else None,
            base_total=parse_amount(row[base_col]) if base_col is not None and base_col < len(row) else None,
            adjusted_total=parse_amount(row[adjusted_col]) if adjusted_col is not None and adjusted_col < len(row) else None,
            unit=unit or None,
            quantity=quantity,
        ))
    return parsed if parsed.rows else None
