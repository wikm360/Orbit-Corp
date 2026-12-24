"""Deterministic Persian number / date / document-number parsing (the model never produces the final number)."""

from decimal import Decimal

import pytest

from app.features.daily_expenses import numbers_fa as n


def test_user_example_amount():
    result = n.parse_amount_text("یک میلیارد و پانصد و سی و چهار میلیون و پانصد هزار ریال")
    assert result.ok and result.value == Decimal("1534500000") and result.unit == "rial"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("سی و پنج میلیون", 35_000_000),
        ("پونصد هزار", 500_000),  # colloquial STT spelling
        ("یه میلیون و دویست هزار", 1_200_000),
        ("صد و بیست و پنج میلیون و ششصد هزار", 125_600_000),
        ("دو میلیارد و هشتصد و هفتاد و هشت میلیون", 2_878_000_000),
        ("چهار صد و پنجاه هزار", 450_000),  # «چهار صد» spoken apart
        ("۳۵ میلیون", 35_000_000),
        ("35,000,000", 35_000_000),
        ("1534500000", 1_534_500_000),
        ("هزار میلیارد", 10**12),
        ("هفت میلیون و پانصد", 7_000_500),
    ],
)
def test_amounts(text, expected):
    result = n.parse_amount_text(text)
    assert result.ok and result.value == Decimal(expected)


def test_toman_is_converted_to_rial():
    result = n.parse_amount_text("دویست و پنجاه هزار تومان")
    assert result.ok and result.value == Decimal("2500000") and result.unit == "toman"


@pytest.mark.parametrize("text", ["", "مبلغ", "سی تا کیک", "ابزار"])
def test_unreadable_amounts_are_not_guessed(text):
    assert not n.parse_amount_text(text).ok


def test_user_example_doc_number():
    result = n.parse_doc_number("هزار و چهارصد و پنج دو صفر چهل و هفت یازده")
    assert result.ok and result.value == "1405004711"
    assert result.alternatives == ["1405204711"]  # «دو صفر» read as the digits 2,0 — offered, never silently chosen


def test_doc_number_variants():
    assert n.parse_doc_number("1405004711").value == "1405004711"
    assert n.parse_doc_number("هزار و چهارصد و پنج صفر صفر چهل و هفت یازده").value == "1405004711"
    bad = n.parse_doc_number("پنج شش")
    assert not bad.ok


def test_user_example_date():
    date = n.parse_jalali_date_words("بیست و یک مهرماه هزار و چهارصد و پنج")
    assert date.ok and date.text == "1405/07/21" and not date.year_assumed
    assert n.parse_jalali_date_words("بیست و یکم مهر ماه هزار و چهارصد و پنج").text == "1405/07/21"


def test_date_without_year_uses_default_and_is_flagged():
    date = n.parse_jalali_date_words("سی ام آبان", default_year=1405)
    assert date.text == "1405/08/30" and date.year_assumed
    assert not n.parse_jalali_date_words("سی ام آبان").ok  # no default → not guessed


@pytest.mark.parametrize(
    "text,expected",
    [("1405/07/21", "1405/07/21"), ("۱۴۰۵/۰۷/۲۱", "1405/07/21"), ("اول فروردین هزار و چهارصد و پنج", "1405/01/01"),
     ("دوم دی ۱۴۰۵", "1405/10/02")],
)
def test_other_date_forms(text, expected):
    assert n.parse_jalali_date_words(text).text == expected


def test_impossible_dates_are_rejected():
    assert not n.parse_jalali_date_words("سی و یک مهر هزار و چهارصد و پنج").ok  # mehr has 30 days
    assert not n.parse_jalali_date_words("خیلی وقت پیش").ok


@pytest.mark.parametrize(
    "text,expected",
    [
        ("سه هفت و چهارصد و پنج", "1405/07/03"),  # the real STT sample: day=3 month=7 year=1405, no month name
        ("بیست و یک هفت هزار و چهارصد و پنج", "1405/07/21"),
        ("3 7 1405", "1405/07/03"),
        ("سی ام آبان", None),  # month NAME path unchanged (needs a year or a default)
    ],
)
def test_numeric_spoken_dates(text, expected):
    assert n.parse_jalali_date_words(text).text == expected


def test_numeric_spoken_date_without_year_is_flagged_and_impossible_ones_rejected():
    date = n.parse_jalali_date_words("سه هفت", default_year=1405)
    assert date.text == "1405/07/03" and date.year_assumed
    assert not n.parse_jalali_date_words("سی و یک هفت چهارصد و پنج").ok  # mehr has 30 days
    assert not n.parse_jalali_date_words("سه سیزده چهارصد و پنج").ok  # month 13
    assert not n.parse_jalali_date_words("پنج").ok  # a lone number is not a date


def test_the_real_stt_sample_numbers_end_to_end():
    assert n.parse_doc_number("هزار و چهارصد و پنج دو صفر چهل و سه صفر سه").value == "1405004303"
    assert [n.parse_amount_text(t).value for t in ("هفتصد و هفتاد هزار ریال", "بیست میلیون و پانصد هزار ریال", "هفت میلیون ریال")] == [
        Decimal(770_000), Decimal(20_500_000), Decimal(7_000_000)]


STT_SAMPLE = ("کی می سند به شمار فرعی هزار و چهارصد و پنج دو صفر چهل و سه صفر سه پروژه زرنسیریز در وجه ضء د نی کردستانی "
              "یک فق فاکتور خوراکی به مبلغ هفتصد و هفتاد هزار ریال")


def test_doc_number_is_found_in_the_transcript_without_the_model():
    words = n.find_doc_number_words(STT_SAMPLE)
    assert words == "هزار و چهارصد و پنج دو صفر چهل و سه صفر سه"
    assert n.parse_doc_number(words).value == "1405004303"
    assert n.find_doc_number_words("شماره سند هزار و چهارصد و پنج دو صفر چهل و هفت یازده در وجه") == "هزار و چهارصد و پنج دو صفر چهل و هفت یازده"
    assert n.find_doc_number_words("یک سند در وجه فلانی به مبلغ ده میلیون") is None  # «سند» with no number after it
    assert n.find_doc_number_words("شماره فرعی پنج شش") is None  # not a valid 14xxxxxxxx number → not guessed
