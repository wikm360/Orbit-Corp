"""Income / statement sheets: priced work lines with their escalation, the footer totals, the «income vs expense»
box and the monthly fiscal-year income list."""

import re
from decimal import Decimal
from typing import Any

from app.features.data_lab.extraction.model import Sheet, close, fingerprint, label, money, number, text

_L = label
_RIAL_CELL = re.compile(r"(?:ریال\s*)?(-?\d[\d,٬]*(?:\.\d+)?)")
_MONTHS = tuple(label(m) for m in ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"))

_FOOTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # first match wins
    ("cumulative_statement", ("وضعیت تجمعی",)),
    ("income_cumulative", ("درآمد از ابتدا",)),
    ("income_net_of_deductions", ("درآمد با کس",)),
    ("income_with_materials", ("درآمد با پی",)),
    ("income_total", ("جمع کل درآمد",)),
    ("adjustment_total", ("جمع تعدیل",)),
    ("statement_without_overhead", ("وضعیت بدون",)),
    ("statement_with_factors", ("وضعیت با",)),
    ("material_difference", ("تفاوت مصالح",)),
    ("claims", ("مطالبات",)),
    ("deductions", ("کسورات",)),
)


def _header(sheet: Sheet) -> int | None:
    for r in range(min(sheet.n_rows, 25)):
        quantity = sheet.col_of(r, "حجم") if sheet.col_of(r, "حجم") is not None else sheet.col_of(r, "تعداد دستگاه")
        if quantity is None or sheet.col_of(r, "قیمت واحد") is None:
            continue
        if sheet.col_of(r, "فعالیت") is not None or sheet.col_of(r, "موضوع") is not None or sheet.col_of(r, "شرح") is not None:
            return r
    return None


def is_income_sheet(sheet: Sheet) -> bool:
    return _header(sheet) is not None and (any(True for _ in sheet.find("درآمد")) or any(True for _ in sheet.find("ضریب")))


def _cell_money(sheet: Sheet, r: int, c: int) -> Decimal | None:
    value = sheet.value(r, c)
    parsed = money(value)
    if parsed is not None or sheet.grid.source == "xlsx" or not isinstance(value, str):
        return parsed
    match = _RIAL_CELL.search(value)  # PDF cells often carry the neighbouring factor too
    return money(match.group(1)) if match else None


def _columns(sheet: Sheet, header: int) -> dict[str, int]:
    cols: dict[str, int] = {}
    for c in range(sheet.width(header)):
        lab = sheet.lab(header, c)
        if not lab:
            continue
        if _L("مبلغ تعدیل") in lab:
            key = "adjustment"
        elif _L("ضریب تعدیل") in lab:
            key = "adjustment_factor"
        elif _L("ضریب شکست") in lab:
            key = "breakage_factor"
        elif _L("بالاسری") in lab and _L("با") not in lab.split():
            key = "overhead_factor"
        elif _L("منطقه") in lab:
            key = "regional_factor"
        elif _L("پیشنهادی") in lab and _L("کل") not in lab.split():
            key = "proposed_factor"
        elif _L("مبلغ فصل") in lab:
            key = "chapter_amount"
        elif lab.endswith(_L("فصل")) and len(lab) <= 8:
            key = "chapter"
        elif _L("شاخص مبنا") in lab or _L("سه ماهه") in lab and "index_base" not in cols:
            key = "index_base"
        elif _L("شاخص") in lab:
            key = "index_work"
        elif _L("اعمال") in lab:
            key = "amount_factored"
        elif _L("قیمت واحد") in lab:
            key = "unit_rate"
        elif lab == _L("واحد"):
            key = "unit"
        elif lab == _L("کل"):
            key = "amount"
        elif _L("حجم") in lab or _L("تعداد دستگاه") in lab:  # machine-rental income is counted in machines
            key = "quantity"
        elif _L("فعالیت") in lab or _L("موضوع") in lab:
            key = "description"
        elif lab == _L("شرح"):
            key = "item"
        elif _L("ردیف") in lab:
            key = "row_no"
        else:
            continue
        cols.setdefault(key, c)
    if "description" not in cols and "item" in cols:
        cols["description"] = cols.pop("item")
    return cols


def _first_money_right(sheet: Sheet, r: int, c: int, reach: int = 12, stop_at_text: bool = True) -> tuple[Decimal | None, int]:
    for col in range(c + 1, min(c + reach, sheet.width(r))):
        value = _cell_money(sheet, r, col)
        if value is not None:
            return value, col
        if stop_at_text and len(sheet.lab(r, col)) > 6:
            break  # the next label of the same footer row
    return None, c


def _footer(sheet: Sheet, start: int) -> dict[str, Decimal]:
    found: dict[str, Decimal] = {}
    block = None
    for r in range(start, sheet.n_rows):
        for c, lab in enumerate(sheet.labels[r]):
            if not lab:
                continue
            kind = next((k for k, words in _FOOTERS if all(_L(w) in lab for w in words)), None)
            if kind is None:
                continue
            block = block or sheet.block("income_totals", r, c)
            sheet.claim(r, c)
            block.grow(r, c)
            value, col = _first_money_right(sheet, r, c)
            if value is None:
                continue
            sheet.claim(r, col)
            block.grow(r, col)
            sheet.add("total", block, r, c, col, {"kind": kind, "amount": value, "label": text(sheet.value(r, c))})
            found.setdefault(kind, value)
    return found


def _comparison_box(sheet: Sheet) -> None:
    """«جمع درآمد … | جمع هزینه | سود یا زیان» with the three numbers one or two rows below."""
    for r, c_income in sheet.find("جمع درآمد"):
        c_expense = sheet.col_of(r, "جمع هزینه", start=c_income + 1)
        c_profit = sheet.col_of(r, "سود", start=c_income + 1)
        if c_expense is None or c_profit is None:
            continue
        block = sheet.block("income_vs_expense", r, c_income)
        for c in (c_income, c_expense, c_profit):
            sheet.claim(r, c)
            block.grow(r, c)
        if r > 0:
            for c in range(sheet.width(r - 1)):
                if _L("مقایسه") in sheet.lab(r - 1, c):
                    sheet.claim(r - 1, c)
                    block.grow(r - 1, c)
        for row in range(r + 1, min(r + 4, sheet.n_rows)):
            values = [_cell_money(sheet, row, c) for c in (c_income, c_expense, c_profit)]
            if all(v is None for v in values):
                continue
            for kind, value, c in zip(("box_income", "box_expense", "box_profit"), values, (c_income, c_expense, c_profit)):
                if value is None:
                    continue
                sheet.claim(row, c)
                sheet.add("total", block, row, c, c, {"kind": kind, "amount": value, "label": text(sheet.value(r, c))})
            break
        return


def _fiscal_months(sheet: Sheet) -> None:
    for r, c in sheet.find("درآمدهای سال مالی"):
        block = sheet.block("fiscal_months", r, c)
        sheet.claim(r, c, c + 2)
        for row in range(r + 1, min(r + 16, sheet.n_rows)):
            month_col = next((col for col in range(c, c + 3) if sheet.lab(row, col) in _MONTHS), None)
            if month_col is None:
                continue
            sheet.claim(row, month_col)
            value, col = _first_money_right(sheet, row, month_col, reach=4)
            if value is None:
                continue
            sheet.claim(row, col)
            sheet.add("total", block, row, month_col, col, {"kind": "fiscal_month_income", "amount": value, "label": text(sheet.value(row, month_col))})
        return


def _width(sheet: Sheet) -> int:
    return max((len(row) for row in sheet.rows), default=0)


def is_continuation(sheet: Sheet, previous: Sheet) -> bool:
    """A PDF page without its own header whose rows fit the columns of the income table on the page before."""
    cols = previous.meta.get("income_columns")
    if not cols or _width(sheet) != previous.meta.get("income_width"):
        return False
    priced = sum(1 for r in range(sheet.n_rows) if _cell_money(sheet, r, cols["unit_rate"]) and text(sheet.value(r, cols["description"])))
    return priced >= 3


def extract_income(sheet: Sheet) -> None:
    header = _header(sheet)
    cols = _columns(sheet, header)
    if "quantity" not in cols or "unit_rate" not in cols:
        sheet.warn("income_header_unreadable", "Quantity or unit price column not found")
        return
    _extract(sheet, header, cols, fingerprint(sheet.lab(header, c) for c in range(min(cols.values()), max(cols.values()) + 1)))


def extract_continuation(sheet: Sheet, previous: Sheet) -> None:
    cols = previous.meta["income_columns"]
    _extract(sheet, -1, cols, previous.meta["income_fingerprint"])


def _extract(sheet: Sheet, header: int, cols: dict[str, int], layout: str) -> None:
    if "description" in cols:
        sheet.meta.update(income_columns=cols, income_width=_width(sheet), income_fingerprint=layout)
    first, last = min(cols.values()), max(cols.values())
    block = sheet.block("income_lines", max(header, 0), first, fingerprint=layout)
    if sheet.grid.source == "pdf-text":
        block.note = "ستون‌ها از روی متن صفحه حدس زده شده‌اند"
    elif header < 0:
        block.note = "ادامه از صفحه‌ی قبل"
    block.grow(max(header, 0), last)
    footer_start = next((r for r in range(header + 1, sheet.n_rows)
                         if any(_L("جمع صورت") in x or _L("جمع کل درآمد") in x or _L("جمع تعدیل") in x for x in sheet.labels[r])), sheet.n_rows)
    for r in range(max(header - 3, 0), footer_start):
        priced = [cols[k] for k in ("quantity", "unit_rate", "amount", "amount_factored") if k in cols]
        if header >= 0 and r <= header + 2 and not any(_cell_money(sheet, r, c) for c in priced):
            sheet.claim(r, first, last)  # header band (may wrap over several rows)
            continue
        if r < header:
            continue
        sheet.claim(r, first, last)
        description = text(sheet.value(r, cols["description"])).strip() if "description" in cols else ""
        quantity = number(sheet.value(r, cols["quantity"]))
        data: dict[str, Any] = {
            "description": description,
            "code": text(sheet.value(r, cols["item"])).strip() or None if "item" in cols else None,
            "unit": text(sheet.value(r, cols["unit"])).strip() or None if "unit" in cols else None,
            "quantity": quantity,
        }
        for key in ("unit_rate", "amount", "amount_factored", "chapter_amount", "adjustment"):
            data[key] = _cell_money(sheet, r, cols[key]) if key in cols else None
        for key in ("breakage_factor", "overhead_factor", "regional_factor", "proposed_factor", "index_base", "index_work", "adjustment_factor"):
            data[key] = number(sheet.value(r, cols[key])) if key in cols else None
        data["chapter"] = text(sheet.value(r, cols["chapter"])).strip() or None if "chapter" in cols else None
        if not any(data[k] for k in ("quantity", "amount", "amount_factored")):
            continue  # price-list template rows carry only a unit price
        sheet.add("income", block, r, first, last, data)

    totals = _footer(sheet, footer_start)
    _comparison_box(sheet)
    _fiscal_months(sheet)

    lines = [rec for rec in sheet.records if rec.dataset == "income"]
    sums = {key: sum((rec.data[key] or Decimal(0) for rec in lines), Decimal(0)) for key in ("amount_factored", "amount")}
    declared = [totals[k] for k in ("statement_with_factors", "statement_without_overhead") if k in totals]
    # Templates differ in which of the two line columns each footer total adds up.
    match = next(((total, value) for total in declared for value in sums.values() if close(value, total)), None)
    if match:
        block.declared_total, block.computed_total, block.check = *match, "reconciled"
    else:
        block.computed_total = sums["amount_factored"] or sums["amount"]
        block.declared_total = declared[0] if declared else None
        block.check = "mismatch" if declared else "no_total"
    sheet.meta["reconciliation"] = {
        "status": block.check, "computed": str(block.computed_total),
        "declared": None if block.declared_total is None else str(block.declared_total), "reason": None,
    }
