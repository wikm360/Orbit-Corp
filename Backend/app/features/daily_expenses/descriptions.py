"""Voucher descriptions in the accountants' own wording (pure).

Real examples this reproduces (Rahkaran ledger, 1405):
  header : «بابت 4 فقره فاکتور خوراکی و مصرفی = کریمی-شهابی»
           «بابت 9 فقره فاکتور خوراکی (کیک و آب معدنی و ساندویچ و ...) = نظریان-عباسلو»
  line   : «بابت 1 فقره فاکتور مصرفی(سرویس کامل موتور برق،نوار خطر،چسب موش) - فروشگاه X به تاریخ 1405/07/16 = کریمی-شهابی»
           (« - فروشگاه» only when the shop was spoken; « به تاریخ …» is the INVOICE date, always written when spoken)
The credit lines carry the header text; each debit line carries its invoice's own sentence.
"""

from dataclasses import dataclass, field


@dataclass
class DescEntry:
    count: int = 1
    label: str = ""  # «مصرفی» — the moein's description word
    items: list[str] = field(default_factory=list)
    vendor: str | None = None
    date: str | None = None
    invoice_number: str | None = None
    payee: str = ""


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in (x.strip() for x in values) if v))


def payee_display(entries: list[DescEntry]) -> str:
    """«کریمی-شهابی»; several payees in one voucher are joined with « و »."""
    names = _unique([e.payee for e in entries])
    return " و ".join(names)


def header_description(entries: list[DescEntry]) -> str:
    total = sum(max(1, e.count) for e in entries)
    labels = _unique([e.label for e in entries])
    text = f"بابت {total} فقره فاکتور" + (f" {' و '.join(labels)}" if labels else "")
    if len(labels) == 1:
        items = _unique([i for e in entries for i in e.items])
        if items:
            text += f" ({' و '.join(items[:3])}{' و ...' if len(items) > 3 else ''})"
    payee = payee_display(entries)
    return f"{text} = {payee}" if payee else text


def line_description(entry: DescEntry) -> str:
    """The invoice's own date (when it was spoken) is always written: the voucher itself is dated by the ledger."""
    text = f"بابت {max(1, entry.count)} فقره فاکتور" + (f" {entry.label}" if entry.label else "")
    items = _unique(entry.items)
    if items:
        text += f"({'،'.join(items)})"
    if entry.vendor:
        text += f" - {entry.vendor.strip()}"
    if entry.date:
        text += f" به تاریخ {entry.date}"
    if entry.invoice_number:
        text += f" به شماره {entry.invoice_number}"
    return f"{text} = {entry.payee.strip()}" if entry.payee.strip() else text
