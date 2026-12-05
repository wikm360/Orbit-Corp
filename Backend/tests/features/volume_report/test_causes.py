"""Cause-board tests (فاز ۱): the deterministic keyword classification and the per-company aggregation. No DB."""

from app.features.volume_report.causes import cause_board, classify_cause


def test_classify_cause_matches_the_fixed_categories():
    assert classify_cause("عدم تأمین لوله و شیرآلات پروژه") == "تأمین منابع"
    assert classify_cause("عدم ابلاغ قرارداد از سوی کارفرما و وجود معارض") == "کارفرما و معارض"
    assert classify_cause("خرابی ماشین حفاری و نیاز به تعمیر") == "نگهداری و خرابی"
    assert classify_cause("عدم نقدینگی و تاخیر در پرداخت صورت وضعیت") == "نقدینگی"
    assert classify_cause("نبود راننده و کمبود نیروی انسانی") == "نیروی انسانی"
    assert classify_cause("توافق با پیمانکار برای تسریع عملیات") == "دیگر"
    assert classify_cause("") == "دیگر"
    assert classify_cause(None) == "دیگر"


def test_cause_board_counts_and_pareto():
    board = cause_board([
        {"company": "الف", "text": "عدم تأمین لوله"},
        {"company": "الف", "text": "معارض کارفرما"},
        {"company": "الف", "text": "خرابی گریدر"},
        {"text": ""},  # blank notes never enter the board
    ])
    assert board["total"] == 3
    assert board["categories"]["تأمین منابع"] == 1
    assert board["categories"]["دیگر"] == 0
    assert sum(item["count"] for item in board["pareto"]) == 3
    assert board["pareto"][0]["count"] == 1  # all ones: any stable order, total sums up
    assert all("category" in note for note in board["notes"])
