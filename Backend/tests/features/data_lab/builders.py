"""Synthetic sheets in the layout anatomy of the real weekly reports (no real data)."""

from app.features.data_lab.extraction.model import SheetGrid


def grid(cells: dict[tuple[int, int], object], name: str = "هزینه الف", *, index: int = 0,
         visibility: str = "visible", hidden_rows: set[int] | None = None, source: str = "xlsx") -> SheetGrid:
    height = max((r for r, _ in cells), default=-1) + 1
    width = max((c for _, c in cells), default=-1) + 1
    rows = [[cells.get((r, c)) for c in range(width)] for r in range(height)]
    return SheetGrid(index, name, visibility, rows, source, hidden_rows or set())


def _row(cells: dict, r: int, start: int, *values) -> None:
    for offset, value in enumerate(values):
        if value is not None:
            cells[(r, start + offset)] = value


def expense_cells(*, grand_total: float | None = 2_470_000, contractor_total_label: bool = True) -> dict:
    """Machines 800,000 + contractors 1,000,000 + materials 300,000 + labor 200,000 + running 170,000 = 2,470,000."""
    cells: dict = {}
    _row(cells, 0, 0, "گزارش هزینه پروژه کارگاه الف از 1405/08/25 الی 1405/09/01")
    cells[(1, 0)] = "1- هزینه ماشین آلات"
    cells[(1, 9)] = "2 - هزینه پیمانکاران جزء"
    _row(cells, 2, 0, "نام", "کد دستگاه", "فعال", "آماده به کار", "خراب", "نبود راننده", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)",
         "شرح کار", None, None, "قیمت کل")
    _row(cells, 3, 0, "بلدوزر 155", "11-1", 50, 10, 10, 0, 70, 10_000, 500_000)
    _row(cells, 4, 0, "کمپرسی آمیکو", "22-2", 30, 0, 0, 40, 70, 10_000, 300_000)
    _row(cells, 3, 9, "اجاره 2 دستگاه بلدوزر", None, None, 600_000)
    _row(cells, 4, 9, "پیمانکار ابنیه", None, None, 400_000)
    _row(cells, 5, 9, "جمع (ریال)" if contractor_total_label else None, None, None, 1_000_000)
    _row(cells, 6, 0, "جمع (ریال)")
    cells[(6, 8)] = 800_000
    _row(cells, 7, 9, "3 - هزینه مصالح")
    _row(cells, 8, 9, "شرح", "مقدار", "قیمت واحد", "قیمت کل")
    _row(cells, 9, 9, "سیمان", 3, 100_000, 300_000)
    _row(cells, 10, 9, "جمع (ریال)", None, None, 300_000)
    _row(cells, 11, 9, "4- هزینه منابع انسانی")
    _row(cells, 12, 9, "تعداد نفرات", None, None, "هزینه (ریال)")
    _row(cells, 13, 9, 12, None, None, 200_000)
    _row(cells, 14, 9, "5- هزینه جاری کارگاه")
    _row(cells, 15, 9, "خوراک و پذیرایی", 150_000, "آب و برق", 20_000)
    _row(cells, 16, 9, 170_000)
    if grand_total is not None:
        _row(cells, 17, 0, "جمع کل هزینه‌ها هفته (ریال)")
        cells[(17, 9)] = grand_total
        _row(cells, 18, 0, "جمع کل هزینه‌ها از ابتدای پروژه تا پایان این ماه (ریال)")
        cells[(18, 9)] = 90_000_000
    # The detail table that breaks the first contractor row down, to the right of the sheet.
    _row(cells, 2, 14, "اجاره 2 دستگاه بلدوزر")
    _row(cells, 3, 14, "ردیف", "پیمانکار", "ساعت", "بها", "جمع کل", "توضیحات")
    _row(cells, 4, 14, 1, "پیمانکار یک", 20, 15_000, 300_000)
    _row(cells, 5, 14, 2, "پیمانکار دو", 20, 15_000, 300_000)
    return cells


def evm_cells(scale: int = 1) -> dict:
    cells: dict = {(0, 2): "شرکت نمونه سازه", (2, 2): "گزارش مدیریت ارزش کسب شده (EVM)"}
    _row(cells, 4, 0, "ردیف", "نام پروژه", "مبلغ قرارداد (ریال)", "مدت پیمان (ماه)", "درصد پیشرفت برنامه ای", "درصد پیشرفت واقعی",
         "کارکرد ماهانه طبق بودجه BCWS", "کارکرد طبق برنامه کارگاه (PV)", "کارکرد ماهانه (EV)", "کارکرد پس از کسر ضریب (ev)",
         "هرینه واقعی (AC)", "CPI=ev/AC", "SPI=EV/PV", "توضیحات")
    _row(cells, 5, 0, 1, "کارگاه الف", 9_000_000_000_000 // scale, 12, 0.5, 0.4, 60_000_000_000 // scale, 60_000_000_000 // scale,
         54_000_000_000 // scale, 41_000_000_000 // scale, 40_000_000_000 // scale, 1.025, 0.9, "کمبود قیر")
    _row(cells, 6, 0, "جمع")
    return cells


def income_cells() -> dict:
    cells: dict = {(0, 0): "گزارش درآمد پروژه کارگاه الف از 1405/08/25 الی 1405/09/01", (1, 0): "درآمد صورت وضعیت"}
    _row(cells, 3, 0, "شرح", "فعالیت", "حجم", "واحد", "قیمت واحد", "کل", "ضریب بالاسری", "کل با اعمال ضرایب", "شاخص مبنا", "مبلغ تعدیل")
    _row(cells, 4, 0, None, "خاکبرداری", 10, "متر مکعب", 1000, 10_000, 1.3, 13_000, 100, 500)
    _row(cells, 5, 0, None, "خاکریزی", None, "متر مکعب", 2000, 0, 1.3, 0)
    _row(cells, 6, 0, "جمع صورت وضعیت با ضرایب")
    cells[(6, 7)] = 13_000
    _row(cells, 8, 0, "مقایسه درآمد و هزینه")
    _row(cells, 9, 0, "جمع درآمد بدون ضریب بالاسری", None, None, None, None, "جمع هزینه (ریال)", None, "سود یا زیان پروژه")
    _row(cells, 10, 0, 10_000, None, None, None, None, 8_000, None, 2_000)
    return cells
