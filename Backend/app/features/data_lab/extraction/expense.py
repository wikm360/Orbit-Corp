"""Weekly expense sheets: machines, contractors (summary + detail tables), materials, consumables, labor, running
costs, on-site sales and the declared totals.

Layout anatomy shared by every company seen so far, although columns move freely:
  left   = the machine table (header row has "کد دستگاه"), then "تهیه اقلام مصرفی" and sometimes "درآمد فروش";
  middle = numbered sections "2 - هزینه پیمانکاران", "3 - مصالح", "4 - منابع انسانی", "5 - هزینه جاری";
  right  = free-form detail tables of the contractor rows (a title, then "ردیف | پیمانکار | …");
  bottom = "جمع کل هزینه‌ها" (period, project-to-date, fiscal-year-to-date).
Everything is located by its labels, never by position.
"""

import re
from decimal import Decimal

from app.features.data_lab.extraction import classify
from app.features.data_lab.extraction.model import Block, Sheet, close, fingerprint, label, money, number, text

_L = label
_STATUS_HEADERS = (
    ("ready", ("آماده", "اماده")),
    ("broken", ("خراب", "تعمیر")),
    ("no_driver", ("راننده",)),
    ("no_fuel", ("سوخت",)),
    ("weather", ("جوی",)),
    ("commute", ("رفت",)),
)
STATUS_KEYS = ("active", "ready", "broken", "no_driver", "no_fuel", "weather", "commute")


def is_expense_sheet(sheet: Sheet) -> bool:
    return any(True for _ in sheet.find("کد دستگاه")) and any(True for _ in sheet.find("هزینه"))


def _is_total_label(lab: str) -> bool:
    return lab.startswith(_L("جمع")) or lab.startswith(_L("مجموع"))


class _Anchors:
    def __init__(self, sheet: Sheet):
        self.contractor = self._section(sheet, "هزینه پیمانکار", None)
        column = self.contractor[1] if self.contractor else None
        self.material = self._section(sheet, "هزینه مصالح", column) or self._section(sheet, "هزینه مواد", column)
        self.labor = self._section(sheet, "منابع انسانی", column)
        # «هزینه جاری کارگاه» is also an ordinary row name in the left-hand tables: only the section column counts.
        self.running = self._section(sheet, "هزینه جاری", column, only_column=True)
        self.consumable = self._section(sheet, "تهیه اقلام مصرفی", None)
        self.sales = self._section(sheet, "درآمد فروش", None)
        self.machine_title = self._section(sheet, "هزینه ماشین", None)
        self.grand = list(sheet.find("جمع کل هزینه"))
        # Set once the contractor header is found; the sections below it share these columns.
        self.desc_col: int | None = column
        self.amount_col: int | None = None

    @staticmethod
    def _section(sheet: Sheet, words: str, column: int | None, only_column: bool = False) -> tuple[int, int] | None:
        """The heading of a section: a numbered one («3 - …») wins, then one in the contractor column."""
        found = list(sheet.find(words))
        if column is not None:
            near = [(r, c) for r, c in found if abs(c - column) <= 2]
            if near or only_column:
                found = near
        numbered = [(r, c) for r, c in found if re.match(r"\d\s*-", sheet.lab(r, c))]
        return next(iter(numbered or found), None)

    def end_row(self, sheet: Sheet, start_row: int, column: int) -> int:
        """First row after `start_row` where another section begins in the same column area, or the grand total."""
        rows = [sheet.n_rows]
        for anchor in (self.contractor, self.material, self.labor, self.running, self.consumable, self.sales):
            if anchor and anchor[0] > start_row and abs(anchor[1] - column) <= 2:
                rows.append(anchor[0])
        rows.extend(r for r, _ in self.grand if r > start_row)
        return min(rows)


# ---- machines ------------------------------------------------------------------------------------------------------


def _machine_header(sheet: Sheet) -> int | None:
    for r, _ in sheet.find("کد دستگاه"):
        if sheet.col_of(r, "هزینه کل") is not None or sheet.col_of(r, "ساعت کل") is not None:
            return r
    return None


def _machine_columns(sheet: Sheet, header: int) -> dict[str, int | list[int]]:
    cols: dict[str, int | list[int]] = {}
    merged = sheet.col_of(header, "نام و کد")
    code = sheet.col_of(header, "کد دستگاه")
    name = merged if merged is not None else sheet.col_of(header, "نام")
    if name is None:
        return {}
    cols["name"] = name
    if merged is None and code is not None:
        cols["code"] = code
    cost = sheet.col_of(header, "هزینه کل", start=name)
    hours = sheet.col_of(header, "ساعت کل", start=name)
    if cost is None and hours is None:
        return {}
    if cost is not None:
        cols["cost"] = cost
    if hours is not None:
        cols["hours"] = hours
    end = (cost if cost is not None else hours) + 1
    for c in range(name, end):
        lab = sheet.lab(header, c)
        if not lab:
            continue
        if lab.startswith(_L("فعال")) and not lab.startswith(_L("فعالیت")):
            cols.setdefault("active", c)
        elif _L("حجم") in lab:
            cols.setdefault("volume", c)
        elif _L("قیمت واحد") in lab:
            cols.setdefault("rates", [])
            cols["rates"].append(c)  # type: ignore[union-attr]
        else:
            for key, words in _STATUS_HEADERS:
                if any(_L(w) in lab for w in words):
                    cols.setdefault(key, c)
                    break
    return cols


def _infer_active_column(sheet: Sheet, header: int, cols: dict, last_row: int) -> int | None:
    """A file printed the «فعال» header empty: take the unlabeled numeric column between the code and «آماده»."""
    start = max(cols.get("code", cols["name"]), cols["name"]) + 1
    stop = cols.get("ready")
    if stop is None:
        return None
    for c in range(start, stop):
        if sheet.lab(header, c):
            continue
        if sum(1 for r in range(header + 1, last_row) if number(sheet.value(r, c))) >= 2:
            return c
    return None


def _pick_rate_column(sheet: Sheet, header: int, cols: dict, last_row: int) -> int | None:
    """Two price columns (last year's and this year's): the one that actually reproduces the cost wins."""
    rates: list[int] = cols.get("rates") or []
    if not rates:
        return None
    hour_cols = [cols[k] for k in ("hours", "volume", "active") if k in cols]

    def matches(c: int) -> int:
        total = 0
        for r in range(header + 1, last_row):
            rate, cost = money(sheet.value(r, c)), money(sheet.value(r, cols.get("cost", -1)))
            if rate and cost and any((h := number(sheet.value(r, col))) and close(rate * h, cost, Decimal("0.01")) for col in hour_cols):
                total += 1
        return total

    return max(rates, key=lambda c: (matches(c), c))


def _split_name_code(raw: str) -> tuple[str, str | None]:
    match = re.search(r"(?:\s*کد)?\s*[:：]?\s*(\d{1,4}(?:\s*-\s*\d{1,4}){1,3}|\d{5,}|\d{2,4}\s*[ع-ی]\s*\d{2,3})\s*$", raw)
    if not match:
        return raw, None
    return raw[: match.start()].strip() or raw, match.group(1).replace(" ", "")


def _machines(sheet: Sheet, anchors: _Anchors) -> tuple[Block, int] | None:
    header = _machine_header(sheet)
    if header is None:
        return None
    cols = _machine_columns(sheet, header)
    if not cols:
        return None
    first = cols["name"]
    last = max(v for k, v in cols.items() if k != "rates" for v in [v])
    if cols.get("rates"):
        last = max(last, *cols["rates"])

    # Where the table stops: a total row, or the next left-hand section.
    last_row, total_row = sheet.n_rows, None
    for r in range(header + 1, sheet.n_rows):
        labs = [sheet.lab(r, c) for c in range(first, last + 1)]
        if any(_is_total_label(x) for x in labs):
            last_row, total_row = r, r
            break
        if any(_L("تهیه اقلام") in x or _L("درآمد فروش") in x for x in labs):
            last_row = r
            break

    if "active" not in cols:
        inferred = _infer_active_column(sheet, header, cols, last_row)
        if inferred is not None:
            cols["active"] = inferred
            sheet.warn("active_header_inferred", f"«فعال» header is empty; column {inferred + 1} used")
    rate_col = _pick_rate_column(sheet, header, cols, last_row)
    block = sheet.block("machines", header, first, fingerprint=fingerprint(sheet.lab(header, c) for c in range(first, last + 1)))
    sheet.claim(header, first, last)
    block.grow(header, last)
    if sheet.grid.source == "pdf-text":
        block.note = "ستون‌ها از روی متن صفحه حدس زده شده‌اند"
    sheet.meta["machine_layout"] = {"cols": cols, "rate_col": rate_col, "first": first, "last": last}
    _machine_rows(sheet, anchors, block, sheet.meta["machine_layout"], range(header + 1, last_row), total_row)
    return block, header


def _machine_rows(sheet: Sheet, anchors: _Anchors, block: Block, layout: dict, rows_range: range, total_row: int | None) -> None:
    cols, rate_col, first, last = layout["cols"], layout["rate_col"], layout["first"], layout["last"]
    for r in rows_range:
        raw_name = text(sheet.value(r, first)).strip()
        statuses = {k: number(sheet.value(r, cols[k])) if k in cols else None for k in STATUS_KEYS}
        hours = number(sheet.value(r, cols["hours"])) if "hours" in cols else None
        volume = number(sheet.value(r, cols["volume"])) if "volume" in cols else None
        rate = money(sheet.value(r, rate_col)) if rate_col is not None else None
        cost = money(sheet.value(r, cols["cost"])) if "cost" in cols else None
        sheet.claim(r, first, last)
        has_number = any(v for v in (*statuses.values(), hours, volume, cost))
        if not raw_name or raw_name == "0":
            if not has_number:
                continue  # an empty template row
            raw_name = ""
        elif money(raw_name) is not None:
            continue  # a stray number in the name column, not a machine
        code = text(sheet.value(r, cols["code"])).strip() or None if "code" in cols else None
        name = raw_name
        if "code" not in cols:
            name, code = _split_name_code(raw_name)
        if code in ("-", "0"):
            code = None
        # Each company pays by its own formula (active hours, active + half of standby, …), so the paid hours are
        # what the money says: cost / unit price.
        paid = (cost / rate).quantize(Decimal("0.01")) if rate and cost is not None else None
        total_hours = hours if hours is not None else volume
        recorded = max(total_hours or Decimal(0), sum((v for v in statuses.values() if v), Decimal(0)))
        flags = []
        if paid is not None and recorded and paid > recorded * Decimal("1.02") + Decimal("0.5"):
            flags.append("paid_exceeds_recorded")
        if cost and not rate:
            flags.append("no_unit_rate")
        if all(v is None for v in statuses.values()):
            flags.append("no_status")
        if not raw_name:
            flags.append("no_name")
        sheet.add("machine", block, r, first, last, {
            "name": name, "code": code, "family": classify.machine_family(name), **statuses,
            "total_hours": total_hours, "work_volume": volume, "paid_hours": paid, "unit_rate": rate, "cost": cost,
        }, flags)

    rows = [rec for rec in sheet.records if rec.block is block]
    block.computed_total = sum((rec.data["cost"] or Decimal(0) for rec in rows), Decimal(0))
    if total_row is not None:
        sheet.claim(total_row, first, last)
        block.grow(total_row, last)
        if "cost" in cols:
            block.declared_total = money(sheet.value(total_row, cols["cost"]))
    elif anchors.grand:
        # Some files label the machine subtotal «جمع کل هزینه‌ها» and print the real grand total further down.
        for r, c in anchors.grand:
            value = money(sheet.value(r, cols.get("cost", -1)))
            if first <= c <= last and value is not None and close(value, block.computed_total):
                block.declared_total = value
                sheet.claim(r, c)
                sheet.claim(r, cols["cost"])
                break
    block.check = "no_total" if block.declared_total is None else ("reconciled" if close(block.computed_total, block.declared_total) else "mismatch")


# ---- contractors ---------------------------------------------------------------------------------------------------


def _contractors(sheet: Sheet, anchors: _Anchors, header_hint: int | None) -> tuple[Block, int] | None:
    anchor = anchors.contractor
    if anchor is None:
        return None
    ar, ac = anchor
    header = desc = amount = None
    for r in [*range(ar, ar + 4), *([header_hint] if header_hint is not None else [])]:
        d = sheet.col_of(r, "شرح", start=ac - 1) if 0 <= r < sheet.n_rows else None
        if d is None:
            continue
        a = sheet.col_of(r, "قیمت کل", start=d + 1) or sheet.col_of(r, "مبلغ", start=d + 1) or sheet.col_of(r, "هزینه کل", start=d + 1)
        if a is not None:
            header, desc, amount = r, d, a
            break
    if header is None:
        sheet.warn("contractor_header_missing", "The contractor section has no «شرح | قیمت کل» header")
        return None
    anchors.desc_col, anchors.amount_col = desc, amount
    block = sheet.block("contractors", ar, ac, fingerprint=fingerprint(sheet.lab(header, c) for c in range(desc, amount + 1)))
    sheet.claim(ar, ac)
    sheet.claim(header, desc, amount)
    block.grow(header, amount)
    end = anchors.end_row(sheet, header, ac)
    total_row = None
    for r in range(header + 1, end):
        labs = [sheet.lab(r, c) for c in range(desc, amount + 1)]
        if any(_is_total_label(x) for x in labs):
            total_row = r
            break
        parts = [text(sheet.value(r, c)).strip() for c in range(desc, amount)]
        value = money(sheet.value(r, amount))
        words = [p for p in parts if p and p != "0" and money(p) is None]
        sheet.claim(r, desc, amount)
        if not words and not value:
            continue
        description = words[0] if words else ""
        so_far = sum((rec.data["amount"] or Decimal(0) for rec in sheet.records if rec.block is block), Decimal(0))
        if not words and value and so_far and close(value, so_far, Decimal("0.000001")):
            total_row = r  # the subtotal printed without its «جمع» label
            break
        sheet.add("contractor", block, r, desc, amount, {
            "level": "summary", "description": description, "contractor": " / ".join(words[1:]) or None,
            "category": classify.contractor_category(description), "machine_family": _family_or_none(description),
            "machine_count": classify.machine_count(description), "amount": value,
        }, [] if value is not None else ["no_amount"])
    rows = [rec for rec in sheet.records if rec.block is block]
    block.computed_total = sum((rec.data["amount"] or Decimal(0) for rec in rows), Decimal(0))
    if total_row is not None:
        sheet.claim(total_row, desc, amount)
        block.grow(total_row, amount)
        block.declared_total = money(sheet.value(total_row, amount))
    block.check = "no_total" if block.declared_total is None else ("reconciled" if close(block.computed_total, block.declared_total) else "mismatch")
    return block, amount


def _family_or_none(description: str) -> str | None:
    family = classify.machine_family(description)
    return None if family == "other" else family


def _detail_tables(sheet: Sheet, after_col: int) -> None:
    """The free-form tables to the right of the contractor block: title, header («ردیف | پیمانکار | …»), rows."""
    headers: list[tuple[int, int]] = []
    for r in range(sheet.n_rows):
        c = sheet.col_of(r, "پیمانکار", start=after_col + 1)
        if c is None or sheet.lab(r, c) not in (_L("پیمانکار"), _L("نام پیمانکار"), _L("ن")):
            continue
        headers.append((r, c))
    header_rows = {r for r, _ in headers}
    for r, name_col in headers:
        start = name_col - 1 if _L("ردیف") in sheet.lab(r, name_col - 1) else name_col
        qty_cols: list[int] = []
        rate_col = amount_col = note_col = place_col = None
        for c in range(name_col + 1, sheet.width(r)):
            lab = sheet.lab(r, c)
            if not lab:
                continue
            if _L("موقعیت") in lab:
                place_col = c
            elif lab.startswith(_L("بها")) or _L("قیمت واحد") in lab or _L("نرخ") in lab:
                rate_col = c
            elif lab.startswith(_L("جمع")) or _L("مبلغ") in lab:
                amount_col = amount_col if amount_col is not None else c
            elif _L("توضیح") in lab:
                note_col = c
            else:
                qty_cols.append(c)
        if amount_col is None:
            continue
        right = max(c for c in (amount_col, note_col, rate_col, amount_col + 2) if c is not None)
        right = min(right, sheet.width(r) - 1)
        title = ""
        for above in (r - 1, r - 2):
            for c in range(start, right + 1):
                candidate = text(sheet.value(above, c)).strip()
                if candidate and money(candidate) is None:
                    title = candidate
                    sheet.claim(above, c)
                    break
            if title:
                break
        block = sheet.block("contractor_detail", r, start, fingerprint=fingerprint(sheet.lab(r, c) for c in range(start, right + 1)), note=title)
        sheet.claim(r, start, right)
        block.grow(r, right)
        blanks = 0
        for row in range(r + 1, min(r + 60, sheet.n_rows)):
            if row in header_rows:
                break
            index_cell = text(sheet.value(row, start)).strip() if start < name_col else ""
            if index_cell and money(index_cell) is None:
                break  # the title of the next table
            name = text(sheet.value(row, name_col)).strip()
            amount = money(sheet.value(row, amount_col))
            quantities = {sheet.lab(r, c) or f"c{c}": number(sheet.value(row, c)) for c in qty_cols}
            rate = money(sheet.value(row, rate_col)) if rate_col is not None else None
            if not name and not amount:
                blanks += 1
                if blanks >= 3:
                    break
                if index_cell:
                    sheet.claim(row, start, right)
                continue
            blanks = 0
            sheet.claim(row, start, right)
            if money(name) is not None or _is_total_label(_L(name)):
                continue
            quantity = next((q for q in quantities.values() if q), None)
            flags = []
            if rate and quantity and amount and not close(rate * quantity, amount, Decimal("0.01")):
                flags.append("amount_mismatch")
            sheet.add("contractor", block, row, start, right, {
                "level": "detail", "group_title": title or None, "contractor": name or None,
                "location": (text(sheet.value(row, place_col)).strip() or None) if place_col is not None else None,
                "quantity": quantity, "unit_rate": rate, "amount": amount,
                "description": (text(sheet.value(row, note_col)).strip() or None) if note_col is not None else None,
                "category": classify.contractor_category(title), "machine_family": _family_or_none(title),
                "machine_count": None,
            }, flags)
        block.computed_total = sum((rec.data["amount"] or Decimal(0) for rec in sheet.records if rec.block is block), Decimal(0))


# ---- item tables (materials, consumables, sales) --------------------------------------------------------------------


def _priced_columns(sheet: Sheet, row: int, column: int) -> tuple[int, int, int] | None:
    """(quantity, unit price, total) columns, recognised by quantity × price = total on several rows."""
    seen: dict[tuple[int, int, int], int] = {}
    for r in range(row + 1, min(row + 25, sheet.n_rows)):
        values = [(c, v) for c in range(column + 1, sheet.width(r)) if (v := money(sheet.value(r, c))) and v > 0]
        for i, (qc, quantity) in enumerate(values):
            for j in range(i + 1, len(values)):
                for tc, total in values[j + 1:]:
                    if values[j][1] > 1 and close(quantity * values[j][1], total, Decimal("0.01")):
                        key = (qc, values[j][0], tc)
                        seen[key] = seen.get(key, 0) + 1
    best = max(seen, key=lambda key: seen[key], default=None)
    return best if best is not None and seen[best] >= 2 else None


def _item_table(sheet: Sheet, anchors: _Anchors, kind: str, anchor: tuple[int, int] | None) -> Block | None:
    if anchor is None:
        return None
    ar, ac = anchor
    header = desc = None
    for r in range(ar, min(ar + 5, sheet.n_rows)):
        d = sheet.col_of(r, "شرح", start=max(ac - 1, 0))
        if d is not None and sheet.col_of(r, "قیمت", start=d + 1) is not None:
            header, desc = r, d
            break
    if header is None:
        # Some files drop the «شرح | مقدار | قیمت واحد | قیمت کل» line: the columns are those of the section above.
        desc, total = anchors.desc_col, anchors.amount_col
        if kind == "materials" and desc is not None and total is not None and total - desc >= 3 and abs(ac - desc) <= 2:
            qty, price, note = total - 2, total - 1, "سرستون ندارد؛ ستون‌ها از بخش بالا گرفته شده‌اند"
        elif sheet.meta.get("continuation") and (found := _priced_columns(sheet, ar, ac)):
            desc, (qty, price, total), note = ac, found, "سرستون ندارد؛ ستون‌ها از روی «مقدار × بها = مبلغ» پیدا شده‌اند"
        else:
            return None
        header, unit = ar, None
        block = sheet.block(kind, ar, min(ac, desc), note=note)
        sheet.claim(ar, ac)
    else:
        qty = sheet.col_of(header, "مقدار", start=desc + 1) or sheet.col_of(header, "حجم", start=desc + 1)
        price = sheet.col_of(header, "قیمت واحد", start=desc + 1)
        unit = sheet.col_of(header, "واحد", start=desc + 1)
        if unit == price:
            unit = sheet.col_of(header, "واحد", start=(unit or 0) + 1) if unit is not None else None
        total = sheet.col_of(header, "قیمت کل", start=desc + 1) or sheet.col_of(header, "مبلغ", start=desc + 1)
        if total is None:
            return None
        if unit is not None and (price is not None and unit >= price):
            unit = None
        block = sheet.block(kind, ar, min(ac, desc), fingerprint=fingerprint(sheet.lab(header, c) for c in range(desc, total + 1)))
        sheet.claim(ar, ac)
        sheet.claim(header, desc, total)
        block.grow(header, total)
    total_row = None
    for r in range(header + 1, anchors.end_row(sheet, header, ac)):
        if any(_is_total_label(sheet.lab(r, c)) for c in range(desc, total + 1)):
            total_row = r
            break
        description = text(sheet.value(r, desc)).strip()
        amount = money(sheet.value(r, total))
        quantity = number(sheet.value(r, qty)) if qty is not None else None
        unit_price = money(sheet.value(r, price)) if price is not None else None
        sheet.claim(r, desc, total)
        if (not description or money(description) is not None) and not amount:
            continue
        flags = []
        if quantity and unit_price and amount and not close(quantity * unit_price, amount, Decimal("0.01")):
            flags.append("amount_mismatch")
        sheet.add("cost_item", block, r, desc, total, {
            "kind": kind, "name": description, "unit": (text(sheet.value(r, unit)).strip() or None) if unit is not None else None,
            "quantity": quantity, "unit_price": unit_price, "amount": amount,
        }, flags)
    block.computed_total = sum((rec.data["amount"] or Decimal(0) for rec in sheet.records if rec.block is block), Decimal(0))
    if total_row is not None:
        sheet.claim(total_row, desc, total)
        block.grow(total_row, total)
        block.declared_total = money(sheet.value(total_row, total))
        if block.declared_total is None:
            block.declared_total = next((money(sheet.value(total_row, c)) for c in range(desc + 1, total + 1) if money(sheet.value(total_row, c)) is not None), None)
    block.check = "no_total" if block.declared_total is None else ("reconciled" if close(block.computed_total, block.declared_total) else "mismatch")
    return block


# ---- labor and running costs ----------------------------------------------------------------------------------------


def _labor(sheet: Sheet, anchors: _Anchors) -> Block | None:
    if anchors.labor is None:
        return None
    ar, ac = anchors.labor
    for r in range(ar, min(ar + 6, sheet.n_rows)):
        head = sheet.col_of(r, "تعداد", "نفر", start=max(ac - 1, 0))
        if head is None:
            continue
        cost_col = sheet.col_of(r, "هزینه", start=head + 1)
        if cost_col is None:
            continue
        block = sheet.block("labor", ar, ac, fingerprint=fingerprint((sheet.lab(r, head), sheet.lab(r, cost_col))))
        sheet.claim(ar, ac)
        sheet.claim(r, head, cost_col)
        block.grow(r, cost_col)
        for row in range(r + 1, min(r + 5, sheet.n_rows)):
            headcount, cost = number(sheet.value(row, head)), money(sheet.value(row, cost_col))
            if headcount is None and cost is None:
                continue
            sheet.claim(row, head, cost_col)
            sheet.add("cost_item", block, row, head, cost_col, {
                "kind": "labor", "name": "نیروی انسانی", "unit": "نفر", "quantity": headcount, "unit_price": None, "amount": cost,
            })
            block.computed_total = cost or Decimal(0)
            return block
        return block
    return None


def _running(sheet: Sheet, anchors: _Anchors, labor: Block | None) -> Block | None:
    """Horizontal form: "label | amount" pairs spread over a few rows, sometimes closed by a lone total."""
    if anchors.running is not None:
        ar, ac = anchors.running
        first_row = ar + 1
    elif labor is not None and anchors.desc_col is not None:
        # The «5 - هزینه جاری» heading is missing: the pairs directly below the labor table are the running costs.
        ar, ac = labor.r1 + 1, anchors.desc_col
        first_row = ar
    else:
        return None
    right = anchors.amount_col if anchors.amount_col is not None and anchors.amount_col > ac else ac + 3
    end = anchors.end_row(sheet, ar, ac)
    block = Block("running", ar, ac, ar, ac)
    total = None
    total_labelled = False
    for r in range(first_row, min(ar + 30, end)):
        pending: str | None = None
        labelled = False
        for c in range(ac, min(right + 1, sheet.width(r))):
            raw = sheet.value(r, c)
            if raw is None:
                continue
            value = money(raw)
            if value is None:
                words = text(raw).strip()
                if _L("مجموع") in _L(words) or _L("جمع") in _L(words):
                    total_labelled, pending = True, None
                else:
                    pending, labelled = words, True
                sheet.claim(r, c)
                continue
            sheet.claim(r, c)
            block.grow(r, c)
            if pending and not total_labelled:
                sheet.add("cost_item", block, r, c, c, {"kind": "running", "name": pending, "unit": None, "quantity": None, "unit_price": None, "amount": value})
                pending = None
            elif value and (total_labelled or not labelled):
                total = value
    items = [rec for rec in sheet.records if rec.block is block]
    if anchors.running is not None:
        sheet.claim(ar, ac)
    elif not items and total is None:
        return None
    sheet.blocks.append(block)
    block.computed_total = sum((rec.data["amount"] or Decimal(0) for rec in items), Decimal(0))
    if total is not None:
        block.declared_total = total
        if not any(rec.data["amount"] for rec in items):
            block.computed_total = total
            sheet.add("cost_item", block, block.r1, block.c0, block.c0, {"kind": "running", "name": "هزینه جاری کارگاه (بدون ریز)", "unit": None, "quantity": None, "unit_price": None, "amount": total})
    block.check = "no_total" if block.declared_total is None else ("reconciled" if close(block.computed_total, block.declared_total) else "mismatch")
    return block


# ---- grand totals and reconciliation ---------------------------------------------------------------------------------


def _grand_totals(sheet: Sheet, anchors: _Anchors) -> dict[str, Decimal]:
    found: dict[str, Decimal] = {}
    if not anchors.grand:
        return found
    block = sheet.block("totals", anchors.grand[0][0], anchors.grand[0][1])
    for r, c in anchors.grand:
        lab = sheet.lab(r, c)
        scope = "period"
        if _L("ابتدا") in lab:  # «از ابتدای پروژه / سال مالی / ماه»
            scope = "project_to_date" if _L("پروژه") in lab else "year_to_date" if _L("سال") in lab else "month_to_date"
        value, value_col = None, c
        for col in range(c + 1, min(c + 16, sheet.width(r))):
            candidate = money(sheet.value(r, col))
            if candidate is not None and abs(candidate) >= 1000:
                value, value_col = candidate, col
                break
        sheet.claim(r, c)
        block.grow(r, c)
        if value is None:
            continue
        sheet.claim(r, value_col)
        block.grow(r, value_col)
        sheet.add("total", block, r, c, value_col, {"kind": scope, "amount": value, "label": text(sheet.value(r, c))})
        found[scope] = value  # the last period line is the sheet's grand total
    return found


_COMPONENT_TITLES = {"machines": "ماشین‌آلات", "contractors": "پیمانکاران", "materials": "مصالح", "consumables": "مواد مصرفی",
                     "labor": "نیروی انسانی", "running": "هزینه‌ی جاری"}
_COMPONENTS = tuple(_COMPONENT_TITLES)


def reconcile_expense(sheet: Sheet, blocks: dict[str, Block | None], totals: dict[str, Decimal]) -> None:
    components: dict[str, Decimal] = {}
    for kind in _COMPONENTS:
        block = blocks.get(kind)
        if block is None:
            continue
        value = block.declared_total if block.declared_total is not None else block.computed_total
        components[kind] = value or Decimal(0)
    computed = sum(components.values(), Decimal(0))
    declared = totals.get("period")
    result = {"components": {k: str(v) for k, v in components.items()}, "computed": str(computed),
              "declared": None if declared is None else str(declared), "status": "no_total", "reason": None}
    if declared is None:
        result["reason"] = "شیت جمع کل دوره را ننوشته است"
    elif close(computed, declared):
        result["status"] = "reconciled"
    else:
        # Look for the one explanation that closes the gap, so the analyst sees why and not only that.
        gap = declared - computed
        sales = blocks.get("sales")
        rows_instead = {k: (b.computed_total or Decimal(0)) for k, b in blocks.items() if b is not None and k in components}
        reason = None
        if sales is not None and close(computed - (sales.computed_total or Decimal(0)), declared):
            reason = "با کم کردن فروش کارگاه می‌خواند"
        elif sales is not None and close(computed + (sales.computed_total or Decimal(0)), declared):
            reason = "با افزودن فروش کارگاه می‌خواند"
        elif close(sum(rows_instead.values(), Decimal(0)), declared):
            reason = "با جمع ردیف‌ها می‌خواند؛ جمع یکی از بخش‌ها در فایل نادرست است"
        else:
            for kind, value in components.items():
                if value and close(computed - value, declared):
                    reason = f"جمع کل شیت بخش «{_COMPONENT_TITLES[kind]}» را حساب نکرده است"
                    break
        if reason:
            result["status"] = "explained"
        else:
            result["status"] = "mismatch"
            reason = f"اختلاف بدون توضیح: {gap:,.0f} ریال"
        result["reason"] = reason
    sheet.meta["reconciliation"] = result


def extract_expense(sheet: Sheet) -> None:
    anchors = _Anchors(sheet)
    for anchor in (anchors.machine_title,):
        if anchor:
            sheet.claim(*anchor)
    machines = _machines(sheet, anchors)
    header = machines[1] if machines else None
    contractors = _contractors(sheet, anchors, header)
    if contractors:
        _detail_tables(sheet, contractors[1])
    blocks: dict[str, Block | None] = {
        "machines": machines[0] if machines else None,
        "contractors": contractors[0] if contractors else None,
        "materials": _item_table(sheet, anchors, "materials", anchors.material),
        "consumables": _item_table(sheet, anchors, "consumables", anchors.consumable),
        "sales": _item_table(sheet, anchors, "sales", anchors.sales),
        "labor": _labor(sheet, anchors),
    }
    blocks["running"] = _running(sheet, anchors, blocks["labor"])
    _finish(sheet, anchors, blocks)


def _finish(sheet: Sheet, anchors: _Anchors, blocks: dict[str, Block | None]) -> None:
    totals = _grand_totals(sheet, anchors)
    sheet.meta["expense_blocks"], sheet.meta["expense_totals"] = blocks, totals
    for kind, block in blocks.items():
        if block is not None and block.declared_total is not None:
            sheet.add("total", block, block.r1, block.c0, block.c0, {"kind": kind, "amount": block.declared_total, "label": kind})
    reconcile_expense(sheet, blocks, totals)

    hours = [rec.data["total_hours"] for rec in sheet.records if rec.dataset == "machine" and rec.data["total_hours"]]
    if hours:
        top = max(hours)
        sheet.meta["time_scale"] = "monthly" if top > 168 else "daily" if top <= 12 else "weekly"
        sheet.meta["max_hours"] = str(top)


# ---- a PDF sheet that runs over several pages -------------------------------------------------------------------------


def _machine_like_rows(sheet: Sheet, layout: dict) -> int:
    cols, rate_col = layout["cols"], layout["rate_col"]
    if rate_col is None or "cost" not in cols:
        return 0
    return sum(
        1 for r in range(sheet.n_rows)
        if (name := text(sheet.value(r, cols["name"])).strip()) and money(name) is None
        and money(sheet.value(r, rate_col)) and money(sheet.value(r, cols["cost"])) is not None
    )


def is_continuation(sheet: Sheet, previous: Sheet) -> bool:
    """A PDF page without its own heading that carries further expense sections or more machine rows."""
    if "expense_blocks" not in previous.meta:
        return False
    sections = ("هزینه مصالح", "تهیه اقلام مصرفی", "منابع انسانی", "هزینه جاری", "جمع کل هزینه")
    if any(next(sheet.find(words), None) for words in sections):
        return True
    layout = previous.meta.get("machine_layout")
    return bool(layout) and _machine_like_rows(sheet, layout) >= 3


def extract_continuation(sheet: Sheet, previous: Sheet) -> None:
    sheet.meta["continuation"] = True
    anchors = _Anchors(sheet)
    machines = None
    layout = previous.meta.get("machine_layout")
    if layout:
        sheet.meta["machine_layout"] = layout
        if _machine_like_rows(sheet, layout):  # the last page of a table may carry just one machine
            first, last = layout["first"], layout["last"]
            total_row = next((r for r in range(sheet.n_rows)
                              if any(_is_total_label(sheet.lab(r, c)) for c in range(first, last + 1))), None)
            machines = sheet.block("machines", 0, first, note="ادامه از صفحه‌ی قبل")
            _machine_rows(sheet, anchors, machines, layout, range(sheet.n_rows if total_row is None else total_row), total_row)
    blocks: dict[str, Block | None] = {
        "machines": machines,
        "materials": _item_table(sheet, anchors, "materials", anchors.material),
        "consumables": _item_table(sheet, anchors, "consumables", anchors.consumable),
        "sales": _item_table(sheet, anchors, "sales", anchors.sales),
        "labor": _labor(sheet, anchors),
    }
    blocks["running"] = _running(sheet, anchors, blocks["labor"])
    _finish(sheet, anchors, blocks)


def reconcile_pages(pages: list[Sheet]) -> None:
    """One sheet printed over several pages is one sum: reconcile it once, on the first page."""
    merged: dict[str, Block | None] = {}
    for kind in (*_COMPONENTS, "sales"):
        found = [block for page in pages if (block := page.meta["expense_blocks"].get(kind)) is not None]
        if not found:
            continue
        # A total printed where a table ends covers the rows of the earlier pages too.
        declared = next((b.declared_total for b in reversed(found) if b.declared_total is not None), None)
        computed = sum((b.computed_total or Decimal(0) for b in found), Decimal(0))
        merged[kind] = Block(kind, 0, 0, 0, 0, declared_total=declared, computed_total=computed)
    totals: dict[str, Decimal] = {}
    for page in pages:
        totals.update(page.meta["expense_totals"])
    reconcile_expense(pages[0], merged, totals)
    pages[0].meta["reconciliation"]["pages"] = [page.grid.name for page in pages]
    for page in pages[1:]:
        page.meta.pop("reconciliation", None)
