"""Unit tests for the deterministic entity parsers in sql/rahkaran/entities.py (insurance policies, cheques,
duplicate party names). Real-world samples come from the accountant review form (1405/08/21) and the live
descriptions. These run without a database."""

import sys

sys.path.insert(0, "sql/rahkaran")

from entities import (  # noqa: E402
    CHECK_SLS,
    find_duplicate_groups,
    normalize_party_name,
    parse_check,
    parse_insurance,
    party_name_key,
    zpad_dates,
)


# ---------------------------------------------------------------- jalali dates -------------------------------------------------

def test_zpad_dates_loose_and_two_digit_years():
    assert zpad_dates("از تاریخ 1405/6/5 تا 1405/06/31") == "از تاریخ 1405/06/05 تا 1405/06/31"
    assert zpad_dates("مورخه 93/05/13") == "مورخه 1393/05/13"
    assert zpad_dates("مورخه 04/11/13") == "مورخه 1404/11/13"


# ---------------------------------------------------------------- insurance ----------------------------------------------------

# Sample from the accountant form, بخش الف ۴-ب (voucher 12468)
BODY_THIRD_PARTY = (
    "بابت بیمه نامه شخص ثالث به شماره بیمه نامه 1405/31/90131/90131/3501895 یک دستگاه بیل مکانیکی کوماتسو "
    "پلاک یا موتور بدون شماره کد ( 937 - 15 ) به تاریخ 1405/06/01 بیمه نوین از تاریخ 1405/05/31 تا 1405/06/31"
)


def test_insurance_full_parse():
    p = parse_insurance(BODY_THIRD_PARTY)
    assert p["policy_no"] == "1405/31/90131/90131/3501895"
    assert p["policy_type"] == "شخص ثالث"
    assert p["insurer"] == "بیمه نوین"
    assert p["coverage_start_j"] == "1405/05/31"
    assert p["effective_end_j"] == "1405/06/31"
    assert p["issue_date_j"] == "1405/06/01"
    assert "بیل مکانیکی" in p["vehicle"]
    assert p["parse_status"] == "ok"


def test_insurance_two_digit_year_policy_number_not_confused_with_date():
    p = parse_insurance(
        "بابت بیمه نامه تمام خطر مهندسی (پیمانکاری)  به شماره 169 مورخه 93/05/13 از مورخه 93/05/14 تا 94/05/14 مربوط به پروژه مخزن اب 30000"
    )
    assert p is not None
    assert p["policy_no"] == "169"
    assert p["effective_end_j"] == "1394/05/14"


def test_insurance_contract_number_is_not_a_policy():
    p = parse_insurance("بابت 1.6% حق بیمه صورت وضعیت شماره 3 پروژه بهسازی راه اصلی فهرج - شورگز بر اساس قرارداد 92/13372  تا مورخه 93/06/10")
    # نه شماره بیمه‌نامه است و نه دوره پوشش: یا اصلاً parse نمی‌شود یا بدون policy برچسب می‌خورد
    assert p is None or p["policy_no"] is None


def test_insurance_deposit_line_is_not_a_policy():
    p = parse_insurance("بابت ازاد سازی سپرده بیمه قرارداد حسابرسی و تهیه صورتهای مالی سال مالی منتهی به 31 شهریور 1391")
    assert p is None


def test_insurance_coverage_split_across_fiscal_years():
    # الحاقیه‌ای که دوره بین دو سال مالی تقسیم شده (مسئله ۱۰۰۴ بیمه‌نامه فرم)
    p = parse_insurance(
        "بابت بیمه نامه شخص ثالث به شماره بیمه نامه 1403/31/9013/9013/3010545 یک دستگاه کامیون کمپرسی بیمه نوین "
        "از تاریخ 1403/03/09 تا 1403/06/31"
    )
    assert p["coverage_start_j"] == "1403/03/09"
    assert p["effective_end_j"] == "1403/06/31"
    p2 = parse_insurance(
        "بابت بیمه نامه شخص ثالث به شماره بیمه نامه 1403/31/9013/9013/3010545 یک دستگاه کامیون کمپرسی بیمه نوین "
        "از مورخه 1403/07/01 تا 1404/03/09"
    )
    assert p2["effective_end_j"] == "1404/03/09"


def test_insurance_non_policy_text_is_none():
    assert parse_insurance("پرداخت حقوق مرداد ۱۴۰۵ طبق لیست") is None
    assert parse_insurance("", "") is None


# ---------------------------------------------------------------- cheques ------------------------------------------------------

# نمونه ج-۶ فرم حسابدار
CHECK_SAMPLE = (
    "دریافت چک 1867/250893/41 مورخ 1404/10/05 از بانک ملت به نام آقای عبدالرضا نیکزاد بابت طلب بابت اجرای تعهدات "
    "قرارداد شماره 2446573 به میزان 2,000,000,000 ریال عدم فسخ تعهدات"
)


def test_check_full_parse():
    p = parse_check(CHECK_SAMPLE)
    assert p["check_no"] == "1867/250893/41"
    assert p["bank_name"] == "بانک ملت"
    assert "نیکزاد" in p["holder_name"]
    assert p["action"] == "دریافت"
    assert p["date_on_text_j"] == "1404/10/05"
    assert p["due_date_source"] == "تاریخ چک"
    assert p["parse_status"] == "ok"


def test_check_explicit_due_date_wins():
    p = parse_check("تحویل یک فقره چک به شماره 169/158085 به تاریخ 1405/05/20 از بانک شهر به سرسید 1405/05/15 به آقای بهنام خان زاده بابت بستانکاری پروژه راور")
    assert p["due_date_j"] == "1405/05/15"
    assert p["due_date_source"] == "سررسید"
    assert p["holder_name"] == "بهنام خان زاده"


def test_check_bounced_status():
    p = parse_check("چک شماره 741202/909431 عودتی به علت برگشتی از حساب جاری صادر شده توسط شرکت شیمی ساختمان پارس")
    assert p["status_keyword"] == "برگشتی"


def test_check_word_boundary_action():
    p = parse_check("دریافت چک 9020/796931 به تاریخ 1405/07/20 از جاری شبا بانک صادرات شعبه بم کد 1900133 به نام عباس زابلی زاده غضنفرآبادی بابت اجاره")
    assert p["action"] == "دریافت"  # نه «صدور» از داخل «صادرات»
    assert p["bank_name"] == "بانک صادرات"


def test_check_no_number_is_none():
    assert parse_check("انتقال بین حساب‌های بانکی شرکت") is None


def test_check_sls_are_the_notes_accounts():
    assert CHECK_SLS == ("111303", "211004", "211259")


# ---------------------------------------------------------------- party duplicates ---------------------------------------------

def test_normalize_party_name():
    assert normalize_party_name("شرکت محور گستر نصر") == "محور گستر نصر"
    assert normalize_party_name("عبدالرضا  نیکزاد") == "عبدالرضا نیکزاد"


def test_party_name_key_swaps_tokens():
    assert party_name_key("شفیعی محمد") == party_name_key("محمد شفیعی")
    assert party_name_key("حسن زاده مهدی") == party_name_key("مهدی حسن زاده")


def test_duplicate_groups_exact_token_swap():
    items = [
        {"dl_code": "1", "name_key": party_name_key("شفیعی محمد")},
        {"dl_code": "2", "name_key": party_name_key("محمد شفیعی")},
        {"dl_code": "3", "name_key": party_name_key("شخص کاملاً دیگری")},
    ]
    groups = find_duplicate_groups(items)
    assert len(groups) == 1
    assert {it["dl_code"] for it in groups[0]} == {"1", "2"}


def test_duplicate_groups_fuzzy_are_pairwise_not_chained():
    # «حامد/حمید سلطانی نژاد» جفت مشکوک است ولی «احمد سلطانی نژاد» (شخص متفاوت) نباید به‌خاطر زنجیره ادغام شود
    names = ["سلطانی نژاد حامد", "حمید سلطانی نژاد", "احمد سلطانی نژاد", "سلطانی نژاد داود"]
    items = [{"dl_code": str(i), "name_key": party_name_key(n)} for i, n in enumerate(names, 1)]
    groups = find_duplicate_groups(items)
    sizes = sorted(len(g) for g in groups)
    assert all(size <= 2 for size in sizes), f"fuzzy must be pairwise, got sizes {sizes}"
    assert max(sizes) == 2  # at least the hamed/hamid pair is found


def test_no_group_for_single_entries():
    items = [{"dl_code": "1", "name_key": "علی محمدی"}, {"dl_code": "2", "name_key": "رضا کریمی"}]
    assert find_duplicate_groups(items) == []
