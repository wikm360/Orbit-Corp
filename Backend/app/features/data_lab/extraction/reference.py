"""The «Vlookups» sheet: the company's own reference rates (machines, contractors, income fronts)."""

from app.features.data_lab.extraction.model import Sheet, label, money, text

_L = label


def _header(sheet: Sheet) -> int | None:
    for r in range(min(sheet.n_rows, 5)):
        if sheet.col_of(r, "نام پیمانکار") is not None and sheet.col_of(r, "مبلغ") is not None:
            return r
    return None


def is_reference_sheet(sheet: Sheet) -> bool:
    return "vlookup" in sheet.grid.name.lower() and _header(sheet) is not None


def extract_reference(sheet: Sheet) -> None:
    header = _header(sheet)
    block = sheet.block("reference_rates", 0, 0)
    for r in range(header + 1):
        for c in range(sheet.width(r)):
            if sheet.value(r, c) is not None:
                sheet.claim(r, c)
                block.grow(r, c)
    groups: list[tuple[str, int, dict[str, int]]] = []
    for c in range(sheet.width(header)):
        lab = sheet.lab(header, c)
        if _L("کد دستگاه") in lab:
            cost = sheet.col_of(header, "هزینه", start=c + 1)
            if cost is not None:
                groups.append(("machine_rate", c, {"amount": cost}))
        elif _L("نام پیمانکار") in lab:
            columns = {k: v for k, v in (("subject", sheet.col_of(header, "موضوع", start=c + 1)),
                                         ("amount", sheet.col_of(header, "مبلغ", start=c + 1))) if v is not None}
            if "amount" in columns:
                unit = sheet.col_of(header, "واحد", start=columns["amount"] + 1)
                if unit is not None:
                    columns["unit"] = unit
                combined = sheet.col_of(header, "ترکیب", start=c + 1)
                if combined is not None:
                    columns["combined"] = combined
                groups.append(("contractor_rate", c, columns))
        elif _L("جبهه") in lab:
            amount = sheet.col_of(header, "مبلغ", start=c + 1)
            if amount is not None:
                groups.append(("income_front", c, {"amount": amount}))
    for kind, name_col, columns in groups:
        for r in range(header + 1, sheet.n_rows):
            name = text(sheet.value(r, name_col)).strip()
            if not name or name == "0":
                continue
            amount = money(sheet.value(r, columns["amount"]))
            right = max(columns.values())
            sheet.claim(r, name_col, right)
            if amount is None:
                continue
            sheet.add("rate", block, r, name_col, right, {
                "kind": kind, "name": name, "amount": amount,
                "subject": text(sheet.value(r, columns["subject"])).strip() or None if "subject" in columns else None,
                "unit": text(sheet.value(r, columns["unit"])).strip() or None if "unit" in columns else None,
            })
