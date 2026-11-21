"""Unit prices of the coefficient-layout income sheets (rows with «قیمت واحد», «ضریب بالاسری», «کل با اعمال ضرایب»).

The quantity pipeline deliberately ignores money; this opt-in pass reads it into a separate table keyed by
(report_file, sheet, row_no) so a wrong price can never change what the quantities say. Only the coefficient
layout engages: the plain "کد حجم واحد قیمت" layout stays untouched for now.
"""

from dataclasses import dataclass, field
from typing import Any

from app.features.volume_report.extraction.normalize import normalize_text, parse_quantity


@dataclass
class LinePriceRow:
    row_no: int
    description: str
    kind: str  # quantity | lump ("مقطوع" rows carry the lump sum in the price column)
    unit_price: Any = None
    base_total: Any = None
    adjusted_total: Any = None


@dataclass
class ParsedLinePrices:
    sheet_name: str
    rows: list[LinePriceRow] = field(default_factory=list)


def _text(value: Any) -> str:
    return normalize_text(value) if isinstance(value, str) else ("" if value is None else normalize_text(str(value)))


def parse_line_prices(sheet_name: str, rows: list[list[Any]]) -> ParsedLinePrices | None:
    """None for layouts without the coefficient header (most PDF pages): then nothing is stored, nothing changes."""
    header_index = None
    desc_cols: list[int] = []
    price_col = base_col = adjusted_col = state_col = unit_col = None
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
        description = next((_text(row[c]) for c in desc_cols if c < len(row) and _text(row[c])), "")
        if not description:
            continue
        kind = "lump" if any(_text(c) == "مقطوع" for c in row) else "quantity"
        if kind == "lump":
            # A "مقطوع" row leaves the unit cell empty, so every later cell shifts left by one: the lump sum sits
            # in the واحد column and the price/base columns hold the coefficients. Only the sum is trustworthy.
            lump = parse_quantity(row[unit_col]) if unit_col is not None and unit_col < len(row) else None
            parsed.rows.append(LinePriceRow(row_no=index + 1, description=description, kind="lump", unit_price=lump))
            continue
        parsed.rows.append(LinePriceRow(
            row_no=index + 1,
            description=description,
            kind=kind,
            unit_price=parse_quantity(row[price_col]) if price_col is not None and price_col < len(row) else None,
            base_total=parse_quantity(row[base_col]) if base_col is not None and base_col < len(row) else None,
            adjusted_total=parse_quantity(row[adjusted_col]) if adjusted_col is not None and adjusted_col < len(row) else None,
        ))
    return parsed if parsed.rows else None
