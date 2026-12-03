"""Expense-sheet parser tests: synthetic grids reproducing the real layouts (چنگوله-style machines + side totals,
سهراب-style numbered sections, فراگیر-style merged name+code). No DB, no files."""

from decimal import Decimal

from app.features.volume_report.extraction.expense import parse_expense_sheet


def _changouleh_rows() -> list[list]:
    """چنگوله layout: machines with status columns, a side price column that must not leak into totals."""
    return [
        ["گزارش هزینه پروژه  \"احداث راه ارتباطی بین چاه های و تاسیسات فرآورش چنگوله\"", "", "", "", ""],
        ["1- هزینه ماشین آلات (شرکتی و استیجاری)", "", "", "", "", "", "", "", "", "", "", "", "2 - هزینه پیمانکاران جزء"],
        ["نام ", "کد دستگاه", "فعال", "آماده به کار", "خراب", "نبود راننده", "نبود سوخت", "حجم کار کرد", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)", "شرح کار", "", "قیمت کل"],
        ["کمپرسی", "22-736", 265, 9, 1, 0, 0, 275, 275, 16000000, 4384000000, "کارکرد پیمانکار خاکبرداری", "", 0],
        ["لودر", "12-43", 276, 10, 13, 0, 0, 299, 299, 21000000, 6006000000, "اجاره یک دستگاه دنا پلاس", "", 1500000000],
        ["غلطک", "14-89", 161, 111, 0, 0, 0, 272, 272, 5000000, 1193500000, "اجاره یک دستگاه پژو پارس", "", 0],
        ["جمع (ریال)", "", "", "", "", "", "", "", "", "", 11583500000, "", "", 1500000000],
        ["3- خرید مصالح", "", "", "", "", "", "", "", "", "", "", "", "", ""],
        ["شرح", "", "مقدار", "", "قیمت واحد", "", "", "قیمت کل"],
        ["سیمان", "", 84800, "", 26000, "", "", 2204800000],
        ["آرماتور", "", 0, "", 820000, "", "", 0],
        ["مصالح بتن", "", 424, "", 4500000, "", "", 1908000000],
        ["جمع (ریال)", "", "", "", "", "", "", 4112800000],
        ["4- هزینه منابع انسانی (حقوق، دستمزد)", "", "", "", "", "", "", "", "", "", "", "", "", ""],
        ["جمع (ریال)", "", "", "", "", "", "", "", "", "", "", "", "", 18727150760],
        ["", "", "", "", "", "", "", "", "", "", "", "", "", "تعداد نفرات", "", "", "هزینه (ریال)"],
        ["", "", "", "", "", "", "", "", "", "", "", "", "", 89, "", "", 15314300315],
        ["5- هزینه جاری کارگاه (غذا، برق، آب)", "", "", "", "", "", "", "", "", "", "", "", "", ""],
        ["شرح", "", "مقدار", "", "قیمت واحد", "", "", "قیمت کل"],
        ["هزینه غذا", "", 7, "", 384000000, "", "", 2688000000],
        ["کالاهای مصرفی", "", None, "", None, "", "", 700000000],
        ["جمع کل هزینه‌ها ماه (ریال)", "", "", "", "", "", "", "", "", "", "", "", "", 51537828191],
        ["جمع کل هزینه‌ها از ابتدای پروژه تا پایان این ماه (ریال)", "", "", "", "", "", "", "", "", "", "", "", "", 49005761010],
        ["جمع کل هزینه‌ها از ابتدای سال مالی تا پایان این ماه (ریال)", "", "", "", "", "", "", "", "", "", "", "", "", 6907278248],
    ]


def _sohrab_rows() -> list[list]:
    """سهراب layout: merged ready/fuel status column, a materials block with its own جمع, then labor via تعداد نفرات."""
    return [
        ["گزارش هزینه 18 الی 24 آبان", ""],
        ["1- هزینه ماشین آلات (شرکتی و استیجاری)", "", "", "", "", "", "", "", "", "", "", "2 - هزینه پیمانکاران جزء"],
        ["نام ", "کد دستگاه", "فعال", "آماده به کار/ نبود سوخت", "خراب", "نبود راننده", "حجم کارکرد", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)", "شرح کار"],
        ["کمپرسی", "742", 70, "", "", "", 70, 70, 16000000, 1120000000, "اجاره منزل اهواز"],
        ["ژنراتور 250", "32-96", 70, "", "", "", 70, 70, 7363333, 515433310, "پیمانکار عملیات خاکی"],
        ["جمع (ریال)", "", "", "", "", "", "", "", "", 1635433310],
        ["3- خرید مصالح", "", "", "", "", "", "", "", "", ""],
        ["شرح", "", "مقدار", "", "قیمت واحد", "", "", ""],
        ["خرید خاک پیشرو قرضه", "", 946, "", 2000000, "", "", ""],
        ["خرید ماسه بادی (معدن قرضه)", "", 131, "", 1700000, "", "", ""],
        ["جمع (ریال)", "", "", "", "", "", "", 2114700000],
        ["4- هزینه منابع انسانی (حقوق، د", "", "", "", "", "", "", "", "", ""],
        ["شرح", "", "مقدار", "", "قیمت واحد", "", "", "", "", "", "", "تعداد نفرات", "", "هزینه (ریال)"],
        ["", "", "", "", "", "", "", "", "", "", "", 16, "", 480000000],
        ["5- هزینه جاری کارگاه (غذا، برق", "", "", "", "", "", "", "", "", ""],
        ["هزینه غذا", "", 7, "", 384000000, "", "", 2688000000],
        ["کالاهای مصرفی", "", None, "", None, "", "", 700000000],
        ["جمع کل هزینه‌ها ماه (ریال)", "", "", "", "", "", "", "", "", "", "", "", "", "", 51572676087],
    ]


def test_changouleh_layout_machines_items_labor_totals():
    parsed = parse_expense_sheet(" هرینه  چنگوله", _changouleh_rows())
    assert parsed is not None
    assert parsed.site_name == "احداث راه ارتباطی بین چاه های و تاسیسات فرآورش چنگوله"
    machines = next(s for s in parsed.sections if s.kind == "machine")
    assert len(machines.machines) == 3
    first = machines.machines[0]
    assert first.code == "22-736"
    assert first.statuses["active"] == Decimal(265)
    assert first.hours == Decimal(275)
    assert first.cost == Decimal("4384000000")
    # the machine block's own جمع, with the side price column fenced out
    assert machines.total == Decimal("11583500000")
    materials = [s for s in parsed.sections if s.kind == "material"]
    running = [s for s in parsed.sections if s.kind == "running"]
    assert len(materials) == 1 and len(materials[0].items) == 3
    assert materials[0].total == Decimal("4112800000")
    assert len(running) == 1 and running[0].items[0].description == "هزینه غذا"
    assert parsed.labor_headcount == Decimal(89)
    assert parsed.labor_cost == Decimal("15314300315")
    assert parsed.totals["month"] == Decimal("51537828191")
    assert parsed.totals["project_to_date"] == Decimal("49005761010")
    assert parsed.totals["year_to_date"] == Decimal("6907278248")
    assert parsed.warnings == []


def test_sohrab_layout_merged_status_and_material_kind():
    parsed = parse_expense_sheet("هرینه سهراب", _sohrab_rows())
    assert parsed is not None
    machines = next(s for s in parsed.sections if s.kind == "machine")
    assert machines.machines[0].statuses["ready"] is None  # merged column has no value on this row
    assert machines.machines[1].code == "32-96"
    assert machines.total == Decimal("1635433310")
    materials = next(s for s in parsed.sections if s.kind == "material")
    assert [i.description for i in materials.items] == ["خرید خاک پیشرو قرضه", "خرید ماسه بادی معدن قرضه"]
    assert materials.total == Decimal("2114700000")
    assert parsed.labor_headcount == Decimal(16)
    assert parsed.labor_cost == Decimal("480000000")
    assert parsed.totals["month"] == Decimal("51572676087")


def test_income_sheet_is_not_an_expense_sheet():
    rows = [
        ["گزارش درآمد پروژه آزمایشی", ""],
        ["", "فعالیت", "", "شرح", "واحد", "حجم"],
        ["", "عملیات خاکبرداری", "", "خاک", "متر مکعب", 4156],
    ]
    assert parse_expense_sheet(" درآمد  چنگوله", rows) is None


def test_content_detected_without_expensive_name():
    # a "هرینه"-named sheet is classified as plain "other" today: only the title text can identify it
    rows = _sohrab_rows()
    rows[0][0] = "گزارش هزینه 18 الی 24 آبان"
    parsed = parse_expense_sheet("Sheet1", rows)
    assert parsed is not None and parsed.totals["month"] is not None


def test_unreadable_named_sheet_returns_parsed_with_warning():
    rows = [["گزارش هزینه پروژه \"چیزی\"", ""], ["", "ستونی که جدول ندارد"], [""], [None]]
    parsed = parse_expense_sheet("هزینه چیزی", rows)
    assert parsed is not None and parsed.warnings and parsed.warnings[0]["code"] == "expense_layout_unknown"


def test_currency_prefixed_cost_cells_are_read():
    """Flattened PDF cost cells print «ریال 49,200,000» (audit A6): amounts must survive, headers must stay None."""
    rows = [
        ["گزارش هزینه پروژه \"کارگاه تست\"", "", "", "", ""],
        ["نام ", "کد دستگاه", "فعال", "خراب", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)", "شرح کار"],
        ["کمپرسی", "22-736", 265, 1, 275, "ریال 16,000,000", "ریال 49,200,000", "کارکرد پیمانکار"],
        ["جمع (ریال)", "", "", "", "", "", "ریال 49,200,000", ""],
    ]
    parsed = parse_expense_sheet("هزینه", rows)
    assert parsed is not None
    machines = parsed.sections[0]
    assert machines.machines[0].unit_rate == Decimal("16000000.0000")
    assert machines.machines[0].cost == Decimal("49200000.0000")
    assert machines.total == Decimal("49200000.0000")


def test_flattened_rows_without_any_number_are_dropped_and_flagged():
    """The flattened-PDF gate (audit A4): a merged name/code row with no hours/rate/cost and no status is dropped
    with a counted warning instead of being stored as a machine that says nothing."""
    rows = [
        ["گزارش هزینه پروژه \"کارگاه تست\"", "", "", "", ""],
        ["نام ", "کد دستگاه", "فعال", "خراب", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)", "شرح کار"],
        ["کمپرسی", "22-736", 265, 1, 275, 16000000, 4384000000, "کارکرد پیمانکار"],
        ["عبدالرئوف براهوئی ( بارریزی ) ریال", "22-736 اضافه کار شیفت دوم دستگاه راهسازی سنگین", "", "", "", "", "", ""],
        ["جمع (ریال)", "", "", "", "", "", 4384000000, ""],
    ]
    parsed = parse_expense_sheet("هزینه", rows)
    assert parsed is not None
    machines = parsed.sections[0]
    assert [m.name for m in machines.machines] == ["کمپرسی"]
    assert {"code": "expense_machine_rows_unreadable", "count": 1} in parsed.warnings


def test_status_only_machine_row_stays():
    """A machine that only reports its status this week (no hours/rate/cost yet) is real data, not noise."""
    rows = [
        ["گزارش هزینه پروژه \"کارگاه تست\"", "", "", "", ""],
        ["نام ", "کد دستگاه", "فعال", "خراب", "ساعت کل کارکرد", "قیمت واحد", "هزینه کل (ریال)", "شرح کار"],
        ["کمپرسی", "22-736", 265, 1, 275, 16000000, 4384000000, ""],
        ["لودر", "12-43", "", 9, "", "", "", "در حال تعمیر"],
        ["جمع (ریال)", "", "", "", "", "", 4384000000, ""],
    ]
    parsed = parse_expense_sheet("هزینه", rows)
    machines = parsed.sections[0]
    assert [m.name for m in machines.machines] == ["کمپرسی", "لودر"]
    assert machines.machines[1].statuses["broken"] == Decimal(9)
    assert not any(w["code"] == "expense_machine_rows_unreadable" for w in parsed.warnings)
