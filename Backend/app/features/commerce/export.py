"""XLSX exports. `book_sheet` reproduces the commerce team's original spreadsheet layout: one block per
purchase with its sales listed beside it (purchase cells merged over the block)."""

import io
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .schemas import PurchaseRead, SaleRead, StockRow

_HEADER_FILL = PatternFill("solid", fgColor="163B48")
_EDGE = Side(style="thin", color="C9D1D6")
_BORDER = Border(left=_EDGE, right=_EDGE, top=_EDGE, bottom=_EDGE)


def _safe(value):
    """Text starting with = + - @ would run as a formula in Excel; keep it text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _sheet(wb: Workbook, title: str, columns: list[str], rows: list[list]):
    ws = wb.create_sheet(title[:31])
    ws.sheet_view.rightToLeft = True
    ws.append(columns)
    for row in rows:
        ws.append([_safe(v) for v in row])
    for cells in ws.iter_rows():
        for cell in cells:
            cell.border = _BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=cell.row == 1)
            if isinstance(cell.value, (int, float, Decimal)):
                cell.number_format = "#,##0" if cell.value == int(cell.value) else "#,##0.###"
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for index, name in enumerate(columns, start=1):
        longest = max([len(name)] + [len(str(r[index - 1])) for r in rows[:300] if r[index - 1] is not None])
        ws.column_dimensions[get_column_letter(index)].width = min(longest + 4, 50)
    return ws


def purchases_sheet(wb: Workbook, purchases: list[PurchaseRead]) -> None:
    columns = ["تاریخ خرید", "کالا", "فروشنده", "مقدار", "واحد", "فی خرید", "مبلغ", "ارزش افزوده", "جمع خرید",
               "فروخته‌شده", "مانده", "شماره سند خرید", "توضیحات"]
    _sheet(wb, "خرید", columns, [
        [p.date, p.product_name, p.supplier_name, p.quantity, p.unit, p.unit_price, p.amount, p.vat_amount, p.total,
         p.sold_quantity, p.remaining_quantity, p.doc_no, p.note]
        for p in purchases
    ])


def production_sheet(wb: Workbook, lots: list[PurchaseRead]) -> None:
    columns = ["تاریخ تولید", "کالا", "مقدار", "واحد", "بهای تمام‌شدهٔ هر واحد", "بهای کل", "فروخته‌شده", "مانده",
               "شماره سند", "توضیحات"]
    _sheet(wb, "تولید", columns, [
        [p.date, p.product_name, p.quantity, p.unit, p.unit_price, p.amount, p.sold_quantity, p.remaining_quantity,
         p.doc_no, p.note]
        for p in lots
    ])


def sales_sheet(wb: Workbook, sales: list[SaleRead]) -> None:
    columns = ["تاریخ فروش", "کالا", "خریدار", "مقدار", "واحد", "فی فروش", "مبلغ", "ارزش افزوده", "جمع فروش",
               "بهای خرید", "سود", "از خریدهای", "شماره سند فروش", "توضیحات"]
    _sheet(wb, "فروش", columns, [
        [s.date, s.product_name, s.buyer_name, s.quantity, s.unit, s.unit_price, s.amount, s.vat_amount, s.total,
         s.cost, s.profit, "، ".join(f"{a.purchase_date} {a.supplier_name}" for a in s.allocations), s.doc_no, s.note]
        for s in sales
    ])


def stock_sheet(wb: Workbook, stock: list[StockRow]) -> None:
    columns = ["کالا", "واحد", "کل خرید", "کل فروش", "موجودی", "ارزش موجودی (بدون ارزش افزوده)"]
    _sheet(wb, "موجودی", columns, [
        [r.product_name, r.unit, r.purchased_quantity, r.sold_quantity, r.remaining_quantity, r.stock_value] for r in stock
    ])


def book_sheet(wb: Workbook, purchases: list[PurchaseRead], sales: list[SaleRead]) -> None:
    purchase_columns = ["کالا", "فروشنده", "تاریخ خرید", "مقدار کل", "فی خرید", "ارزش افزوده", "خرید کل", "شماره سند خرید"]
    sale_columns = ["خریدار", "تاریخ فروش", "مقدار فروش", "فی فروش", "فروش کل (با ارزش افزوده)", "سود", "شماره سند فروش"]
    by_lot: dict = {}
    for sale in sales:
        for a in sale.allocations:
            by_lot.setdefault(a.purchase_id, []).append((sale, a))

    rows, blocks = [], []
    for p in sorted(purchases, key=lambda p: (p.date, p.product_name)):
        parts = sorted(by_lot.get(p.id, []), key=lambda item: item[0].date)
        head = [p.product_name, p.supplier_name, p.date, p.quantity, p.unit_price, p.vat_amount, p.total, p.doc_no]
        start = len(rows) + 2
        for index, (sale, a) in enumerate(parts or [(None, None)]):
            if sale is None:
                tail = [None] * len(sale_columns)
            else:
                # A sale split over lots is shown per lot; each part carries its own share of the figures.
                amount = (a.quantity * sale.unit_price).quantize(Decimal("1"))
                total = amount + (amount * sale.vat_rate / 100).quantize(Decimal("1"))
                profit = None if a.unit_cost is None else amount - (a.quantity * a.unit_cost).quantize(Decimal("1"))
                tail = [sale.buyer_name, sale.date, a.quantity, sale.unit_price, total, profit, sale.doc_no]
            rows.append([*(head if index == 0 else [None] * len(head)), *tail, p.remaining_quantity if index == 0 else None])
        if len(parts) > 1:
            blocks.append((start, start + len(parts) - 1))

    columns = [*purchase_columns, *sale_columns, "موجودی انبار"]
    ws = _sheet(wb, "دفتر خرید و فروش", columns, rows)
    for first, last in blocks:
        for column in [*range(1, len(purchase_columns) + 1), len(columns)]:
            ws.merge_cells(start_row=first, start_column=column, end_row=last, end_column=column)


def workbook_bytes(*builders) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for build in builders:
        build(wb)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
