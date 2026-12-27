"""The earned-value sheet. Columns are recognised by their header text, not position. Money is stored in rial:
some companies print the table in million rial, which is detected from the magnitude and flagged."""

import re
from decimal import Decimal
from typing import Any

from app.features.data_lab.extraction.model import Sheet, fingerprint, label, money, number, text

_L = label
_MONEY_KEYS = ("contract_amount", "avg_monthly", "bcws", "pv", "ev", "ev_net", "ac")
_KEYS = ("contract_amount", "duration_months", "avg_monthly", "planned_pct", "actual_pct", "t", "bcws", "pv", "ev",
         "ev_net", "ac", "cpi", "spi")
_PDF_ROW = re.compile(r"^\s*(\d{1,2})\s+(.+?)\s+(\d{1,3}(?:,\d{3}){2,}.*)$")
_PDF_NUMBER = re.compile(r"^-?\d[\d,]*(?:\.\d+)?$")
_MILLION_CEILING = Decimal(100_000_000)  # weekly/monthly work below 100 M rial is not plausible for these projects


def _low(sheet: Sheet, r: int, c: int) -> str:
    return sheet.lab(r, c).lower()


def _header(sheet: Sheet) -> int | None:
    for r in range(min(sheet.n_rows, 20)):
        labs = [x.lower() for x in sheet.labels[r]]
        if any("cpi" in x for x in labs) and any("spi" in x for x in labs):
            return r
    return None


def is_evm_sheet(sheet: Sheet) -> bool:
    return _header(sheet) is not None


def _columns(sheet: Sheet, header: int) -> dict[str, int]:
    cols: dict[str, int] = {}
    for c in range(sheet.width(header)):
        lab = _low(sheet, header, c)
        if not lab:
            continue
        if lab.startswith("cpi"):
            key = "cpi"
        elif lab.startswith("spi"):
            key = "spi"
        elif _L("توضیح") in lab:
            key = "notes"
        elif _L("نام پروژه") in lab:
            key = "project"
        elif _L("مبلغ قرارداد") in lab:
            key = "contract_amount"
        elif _L("متوسط کارکرد") in lab:
            key = "avg_monthly"
        elif lab.startswith(_L("مدت")):
            key = "duration_months"
        elif _L("پیشرفت برنامه") in lab:
            key = "planned_pct"
        elif _L("پیشرفت واقعی") in lab:
            key = "actual_pct"
        elif lab == "t":
            key = "t"
        elif "bcws" in lab:
            key = "bcws"
        elif "ac" in lab.replace("(", " ").replace(")", " ").split() or _L("واقعی") in lab:
            key = "ac"
        elif re.search(r"(?<![a-z])ev(?![a-z/])", lab):
            key = "ev_net" if _L("کسر") in lab or "ev" in cols else "ev"
        elif re.search(r"(?<![a-z])pv(?![a-z])", lab):
            key = "pv"
        else:
            continue
        cols.setdefault(key, c)
    return cols


def _scale(records: list[dict[str, Any]]) -> Decimal:
    values = [abs(r[k]) for r in records for k in ("bcws", "pv", "ev", "ac") if r.get(k)]
    return Decimal(1_000_000) if values and max(values) < _MILLION_CEILING else Decimal(1)


def _pdf_text_rows(sheet: Sheet) -> list[tuple[int, dict[str, Any], int, int]]:
    """A PDF page whose table came out as one text column: split each line into name, numbers and remark."""
    keys = ("contract_amount", "bcws", "pv", "ev", "ev_net", "ac", "cpi", "spi")
    out = []
    for r in range(sheet.n_rows):
        line = " ".join(text(c) for c in sheet.rows[r] if c is not None)
        match = _PDF_ROW.match(line)
        if not match:
            continue
        tokens = match.group(3).split()
        numbers = []
        for token in tokens:
            if not _PDF_NUMBER.match(token):
                break
            numbers.append(money(token))
        data: dict[str, Any] = {"project": match.group(2).strip(), "notes": " ".join(tokens[len(numbers):]) or None,
                                **{k: None for k in _KEYS}}
        data.update(zip(keys, numbers))
        out.append((r, data, 0, max(len(sheet.rows[r]) - 1, 0)))
    return out


def extract_evm(sheet: Sheet) -> None:
    header = _header(sheet)
    cols = _columns(sheet, header)
    single_column = max((len(row) for row in sheet.rows), default=0) <= 1
    rows: list[tuple[int, dict[str, Any], int, int]] = []
    totals_rows: list[int] = []
    if single_column or "project" not in cols:
        rows = _pdf_text_rows(sheet)
        block = sheet.block("evm", header, 0, note="ستون‌ها از متن صفحه جدا شده‌اند")
        for r in range(header + 1):
            sheet.claim(r, 0, max(sheet.width(r) - 1, 0))
    else:
        first, last = min(cols.values()), max(cols.values())
        first = max(first - 1, 0)  # the «ردیف» column
        block = sheet.block("evm", header, first, fingerprint=fingerprint(sheet.lab(header, c) for c in range(first, last + 1)))
        sheet.claim(header, first, last)
        block.grow(header, last)
        for r in range(header + 1, sheet.n_rows):
            name = text(sheet.value(r, cols["project"])).strip()
            lead = sheet.lab(r, first) or _L(name)
            if lead.lower().startswith("t :") or _L("خلاصه کارکرد") in lead or _L("خلاصه کارکرد") in sheet.lab(r, cols["project"]):
                break
            if _L(name).startswith(_L("جمع")) or _L("میانگین") in _L(name) or lead.startswith(_L("جمع")) or _L("میانگین") in lead:
                sheet.claim(r, first, last)
                totals_rows.append(r)
                break
            data: dict[str, Any] = {"project": name, "notes": text(sheet.value(r, cols["notes"])).strip() or None if "notes" in cols else None}
            for key in _KEYS:
                raw = sheet.value(r, cols[key]) if key in cols else None
                data[key] = money(raw) if key in _MONEY_KEYS else number(raw)
                if key in _MONEY_KEYS and data[key] is None and isinstance(raw, str) and raw.strip() and not raw.startswith("#"):
                    data["notes"] = data["notes"] or raw.strip()  # «تعطیلات کارگاهی» typed into a number cell
            sheet.claim(r, first, last)
            if not name or name == "0" or not any(data[k] not in (None, 0) for k in _KEYS):
                if not (name and name != "0" and data["notes"]):
                    continue
            rows.append((r, data, first, last))

    scale = _scale([data for _, data, _, _ in rows])
    for r, data, c0, c1 in rows:
        flags = []
        if scale != 1:
            flags.append("scaled_from_million_rial")
            for key in _MONEY_KEYS:
                if data.get(key) is not None:
                    data[key] = data[key] * scale
        if data.get("cpi") and data.get("ac") and data.get("ev_net"):
            if abs(data["ev_net"] / data["ac"] - data["cpi"]) > Decimal("0.02"):
                flags.append("cpi_mismatch")
        sheet.add("evm", block, r, c0, c1, data, flags)
    sheet.meta["money_scale"] = str(scale)
