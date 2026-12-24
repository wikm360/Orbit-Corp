"""Descriptions reproduce the accountants' real wording."""

from app.features.daily_expenses.descriptions import DescEntry, header_description, line_description


def test_header_matches_the_real_examples():
    entries = [DescEntry(count=3, label="خوراکی", payee="کریمی-شهابی"), DescEntry(count=1, label="مصرفی", payee="کریمی-شهابی")]
    assert header_description(entries) == "بابت 4 فقره فاکتور خوراکی و مصرفی = کریمی-شهابی"


def test_header_lists_examples_for_a_single_category():
    entries = [DescEntry(count=9, label="خوراکی", items=["کیک", "آب معدنی", "ساندویچ", "نوشابه"], payee="نظریان-عباسلو")]
    assert header_description(entries) == "بابت 9 فقره فاکتور خوراکی (کیک و آب معدنی و ساندویچ و ...) = نظریان-عباسلو"


def test_header_without_payee_or_label_still_reads():
    assert header_description([DescEntry(count=2)]) == "بابت 2 فقره فاکتور"


def test_duplicate_labels_and_several_payees():
    entries = [DescEntry(label="مصرفی", payee="الف"), DescEntry(label="مصرفی", payee="ب"), DescEntry(label="حمل", payee="الف")]
    assert header_description(entries) == "بابت 3 فقره فاکتور مصرفی و حمل = الف و ب"


def test_line_description_details():
    e = DescEntry(count=1, label="مصالح", items=["شن نخودی", "ماسه شسته"], vendor="تولیدی شن", date="1405/07/13",
                  invoice_number="8265", payee="ابوذر عبدی")
    assert line_description(e) == "بابت 1 فقره فاکتور مصالح(شن نخودی،ماسه شسته) - تولیدی شن به تاریخ 1405/07/13 به شماره 8265 = ابوذر عبدی"


def test_invoice_date_is_always_written_and_the_shop_follows_a_dash():
    e = DescEntry(count=1, label="خوراکی", items=["نان"], vendor="فروشگاه رحمانی", date="1405/07/16", payee="ضیاءدینی-سلطانی")
    assert line_description(e) == "بابت 1 فقره فاکتور خوراکی(نان) - فروشگاه رحمانی به تاریخ 1405/07/16 = ضیاءدینی-سلطانی"
    assert " - " not in line_description(DescEntry(label="خوراکی", date="1405/07/16", payee="الف"))  # no shop → no dash
    assert "به تاریخ" not in line_description(DescEntry(label="خوراکی", payee="الف"))  # no date spoken → none written
