"""Export: the 50-column header must equal the sample voucher file column-by-column; only confirmed cells fill."""

import io
from types import SimpleNamespace

import openpyxl

from app.features.daily_payments import export

# The exact header of the reference sample (`سند حسابداری نمونه.xlsx`), read straight from that file —
# including the trailing space of «بستانکار ارز مبنا ».
SAMPLE_HEADER = [
    "ردیف کمکی", "شماره فرعی", "تاریخ", "شرح", "شرح به زبان دوم", "نمایش فیلدهای ارزی", "ردیف قلم",
    "کد معین", "حروف اختصاری ارز", "حروف اختصاری ارز مبنا", "شرح قلم", "شماره پیگیری", "تاریخ پیگیری",
    "تعداد", "شرح به زبان دوم قلم", "بدهکار", "بستانکار", "نرخ ارز", "نرخ تبدیل", "بدهکار ارزی",
    "بستانکار ارزی", "بدهکار ارز مبنا", "بستانکار ارز مبنا ", "سطح 4", "سطح 5", "سطح 6", "سطح 7", "سطح 8",
    "سطح 9", "سطح 10", "سطح 11", "سطح 12", "سطح 13", "سطح 14", "سطح 15", "سطح 16", "سطح 17", "سطح 18",
    "سطح 19", "سطح 20", "وضعیت مالیاتی", "نوع معامله", "کالا یا خدمت یا تکلیفی", "خرید یا فروش",
    "شماره شخص/شرکت", "مبلغ مالیات", "مبلغ عوارض", "ماهیت دوره", "مالیات غیر قابل استرداد",
    "عوارض غیر قابل استرداد",
]


def _line(**overrides):
    base = dict(
        voucher_date="1405/07/20",
        line_no=1,
        moein_code="211238",
        level4_code="251001",
        level5_code="661279",
        debit=2110000000,
        description="پرداخت به حساب (عباس جهاندار ملک آبادی) به شماره شبا (IR120570000000123456789012) بابت پروژه (چنگوله)",
        sheba="IR120570000000123456789012",
    )
    return SimpleNamespace(**{**base, **overrides})


def _read(lines):
    payload = export.build_voucher_xlsx(lines)
    wb = openpyxl.load_workbook(io.BytesIO(payload))
    return wb.active


def test_header_matches_sample_exactly():
    assert export.VOUCHER_COLUMNS == SAMPLE_HEADER
    assert len(export.VOUCHER_COLUMNS) == 50
    ws = _read([_line()])
    header = [c.value for c in ws[1]]
    assert header == SAMPLE_HEADER
    assert ws.cell(row=1, column=23).value == "بستانکار ارز مبنا "  # trailing space preserved


def test_only_confirmed_columns_are_filled():
    ws = _read([_line()])
    row = [c.value for c in ws[2]]
    filled = {SAMPLE_HEADER[i]: v for i, v in enumerate(row) if v is not None}
    assert filled == {
        "ردیف کمکی": 1,  # R2: one single document
        "تاریخ": "1405/07/20",  # R3: jalali date of the input row
        "ردیف قلم": 1,  # R2: continuous 1..n
        "کد معین": 211238,  # numeric — Rahkaran's importer rejects text in numeric columns
        "حروف اختصاری ارز مبنا": "IRR",
        "شرح": "پرداخت به حساب اشخاص طبق سند",  # fixed voucher-head phrase (accountant's instruction)
        "شرح قلم": filled["شرح قلم"],  # the per-payment R9 sentence
        "بدهکار": 2110000000.0,  # real number, never text (R1: debit only, بستانکار stays empty)
        "سطح 4": 251001,
        "سطح 5": 661279,
    }
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("بستانکار") + 1).value is None
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("سطح 6") + 1).value is None


def test_line_numbers_run_1_to_n():
    ws = _read([_line(line_no=1), _line(line_no=2), _line(line_no=3)])
    assert [ws.cell(row=r, column=SAMPLE_HEADER.index("ردیف قلم") + 1).value for r in (2, 3, 4)] == [1, 2, 3]
    assert [ws.cell(row=r, column=SAMPLE_HEADER.index("ردیف کمکی") + 1).value for r in (2, 3, 4)] == [1, 1, 1]


def test_missing_level_codes_stay_empty_not_zero():
    ws = _read([_line(level4_code=None, level5_code=None)])
    row = [c.value for c in ws[2]]
    assert row[SAMPLE_HEADER.index("سطح 4")] is None
    assert row[SAMPLE_HEADER.index("سطح 5")] is None
    assert row[SAMPLE_HEADER.index("کد معین")] == 211238  # unmatched person still exports (R6), numeric


def test_head_description_is_fixed_and_line_description_is_detailed():
    description = "پرداخت به حساب (X) به شماره شبا (IR12-0570-0000-0012-3456-7890-12) بابت پروژه (چنگوله)"
    ws = _read([_line(description=description)])
    # «شرح» = fixed voucher-head phrase for every line; «شرح قلم» = the per-payment sentence.
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("شرح") + 1).value == "پرداخت به حساب اشخاص طبق سند"
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("شرح قلم") + 1).value == description


def test_formula_injection_guard():
    ws = _read([_line(description="=cmd|' /C calc'!A0", sheba=None)])
    # The user-supplied line description is guarded in «شرح قلم»; «شرح» is the fixed constant phrase.
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("شرح قلم") + 1).value == "'=cmd|' /C calc'!A0"
    assert ws.cell(row=2, column=SAMPLE_HEADER.index("شرح") + 1).value == "پرداخت به حساب اشخاص طبق سند"
