"""Parser against the real fixture (Book1000.xlsx = the actual uploaded sheet) + synthetic edge cases."""

import io
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app.core.exceptions import BadRequestError
from app.features.daily_payments import parser

FIXTURE = Path(__file__).parent / "fixtures" / "Book1000.xlsx"


def _parse(max_rows: int = 1000) -> parser.ParseResult:
    return parser.parse_workbook(FIXTURE.read_bytes(), max_rows=max_rows)


def test_fixture_rows_totals_and_total_row_dropped():
    result = _parse()
    # 18 expense rows + one جمع row (dropped, kept as file_total) + a تسهیلات row the owner removes in
    # production — the parser is generic, no special logic for it (R8).
    assert len(result.rows) == 18
    assert result.file_total == Decimal("89975806320")
    assert result.input_total == result.file_total
    assert not parser.total_mismatch(result)
    assert not any(r.raw_name.strip() == "جمع" for r in result.rows)


def test_fixture_sheet_names_and_two_dates():
    result = _parse()
    assert {r.sheet_name for r in result.rows} == {"20 مهر"}
    assert {r.voucher_date for r in result.rows} == {"1405/07/20", "1405/07/21"}


def test_fixture_amounts_and_row_numbering():
    result = _parse()
    assert result.rows[0].amount == Decimal("2110000000")
    assert result.rows[0].project_name == "چنگوله"
    assert result.rows[0].voucher_date == "1405/07/20"
    assert [r.row_no for r in result.rows] == list(range(1, 19))


def test_fixture_name_cleaning_not_rebuilding():
    result = _parse()
    by_raw = {r.raw_name: r for r in result.rows}
    # Trailing space in the real cell is stripped — no name re-invention.
    assert "محمدرضا زمانی" in by_raw
    # Hyphen normalizes to a space for matching (name_norm), raw name keeps its punctuation.
    assert by_raw["غفاری-سعید"].name_norm == "غفاری سعید"
    assert "شرکت بیستون راه ماشین" in by_raw  # companies ride the same person path (R8)


def test_fixture_deposited_stored_but_ignored():
    result = _parse()
    # The واریزی column of the real file is empty for expense rows; it is stored only (R4).
    assert all(r.deposited is None for r in result.rows)


def test_parse_amount_variants():
    assert parser.parse_amount("1,234,567") == Decimal("1234567")
    assert parser.parse_amount("۲۱۱۰۰۰۰۰۰۰") == Decimal("2110000000")
    assert parser.parse_amount(" ۵۰۰  ") == Decimal("500")
    assert parser.parse_amount(1234) == Decimal("1234")
    assert parser.parse_amount("abc") is None
    assert parser.parse_amount("") is None
    assert parser.parse_amount(None) is None


def test_jalali_date_normalization():
    assert parser.normalize_jalali_date("1405/07/20") == "1405/07/20"
    assert parser.normalize_jalali_date("1405-7-2") == "1405/07/02"
    assert parser.normalize_jalali_date("۱۴۰۵/۰۷/۲۰") == "1405/07/20"
    assert parser.normalize_jalali_date("1405/13/01") is None
    assert parser.normalize_jalali_date("1405/11/31") is None  # بهمن has 30 days
    assert parser.normalize_jalali_date(" nonsense ") is None


def _build_sheet(rows: list[tuple], total: str | None = None) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "test"
    ws.append([])  # blank first row: label header sits on row 2 in real files
    ws.append([None, None, None, None, None, None, "پروژه", "تاریخ", "شرح پرداختی های مورخه", "واریزی", "هزینه"])
    ws.append([])
    for name, date, amount in rows:
        ws.append([None, None, None, None, None, None, "چنگوله", date, name, None, amount])
    if total is not None:
        ws.append([None, None, None, None, None, None, None, None, "جمع", "0", total])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_total_mismatch_warning_condition():
    # Spec: a difference of more than 1 rial is a mismatch warning (≤ 1 rial passes).
    data = _build_sheet([("شخص الف", "1405/07/20", "1000"), ("شخص ب", "1405/07/20", "2000")], total="3002")
    parsed = parser.parse_workbook(data, max_rows=10)
    assert parsed.input_total == Decimal("3000") and parsed.file_total == Decimal("3002")
    assert parser.total_mismatch(parsed)

    within_tolerance = _build_sheet([("شخص الف", "1405/07/20", "1000")], total="1001")
    assert not parser.total_mismatch(parser.parse_workbook(within_tolerance, max_rows=10))

    exact = _build_sheet([("شخص الف", "1405/07/20", "1000")], total="1000")
    assert not parser.total_mismatch(parser.parse_workbook(exact, max_rows=10))

    no_total = _build_sheet([("شخص الف", "1405/07/20", "1000")])
    assert not parser.total_mismatch(parser.parse_workbook(no_total, max_rows=10))


def test_max_rows_limit():
    data = _build_sheet([(f"شخص {i}", "1405/07/20", "100") for i in range(5)])
    with pytest.raises(BadRequestError, match="Too many rows"):
        parser.parse_workbook(data, max_rows=3)


def test_invalid_file_raises_bad_request():
    with pytest.raises(BadRequestError, match="Invalid Excel"):
        parser.parse_workbook(b"not an excel file", max_rows=10)


def test_file_without_rows_raises():
    data = _build_sheet([])
    with pytest.raises(BadRequestError, match="No payment rows"):
        parser.parse_workbook(data, max_rows=10)


def test_fallback_columns_without_labels():
    # Same G–K layout but header row deleted: the known coordinates keep it working.
    wb = openpyxl.Workbook()
    ws = wb.active
    for name, date, amount in [("شخص الف", "1405/07/20", "500")]:
        ws.append([None, None, None, None, None, None, "چنگوله", date, name, None, amount])
    buffer = io.BytesIO()
    wb.save(buffer)
    parsed = parser.parse_workbook(buffer.getvalue(), max_rows=10)
    assert len(parsed.rows) == 1 and parsed.rows[0].raw_name == "شخص الف"
