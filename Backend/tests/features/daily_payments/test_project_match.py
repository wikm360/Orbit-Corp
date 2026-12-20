"""Project-name ladder (pure): fuzzy against registered names, tiered search over real 66xxxx titles.

The titles and codes below are the REAL Rahkaran centers (verified against the accounting DB); the expectations
are what was validated with the owner's own project list (see .agents/flows/daily-payments.md → «تطبیق پروژه»).
"""

import pytest

from app.features.daily_payments import project_match as pm
from app.features.daily_payments.rahkaran import DlCandidate

CENTERS = [
    DlCandidate(code, title)
    for code, title in [
        ("661279", "احداث راه ارتباطی بین چاه هایCGW-1,CG-2 وتاسیسات فرآورش سیار(MOS)میدان نفتی چنگوله به روشEPC"),
        ("661070", "دفتر مرکزی"),
        ("661254", "دفترمرکزی"),
        ("661278", "تکمیل زیرسازی و آسفالت محور کرمان-دیهوک قطعه 6(راور-دیهوک حد فاصل کیلومتر53 الی73)"),
        ("661285", "احداث باند دوم محور زرند - سیریز (قطعه اول کیلومتر 000+0 تا 000+18)"),
        ("661287", "احداث راه های ارتباطی و سایر زیر ساخت های سایت گردشگری طبیعی - باغی جگین"),
        ("661283", "احداث محوطه های سرچاهی شماره 3 و 4 و 8 میدان نفتی سهراب"),
        ("661265", "(15/1401/13729)عملیات تکمیل باند دوم سیرجان-قطروئیه و حاده اتصالی مجتمع گل گهر به بزرگراه بندرعباس"),
        ("661143", "پروژه قطعه 1 باند دوم سیرجان-فساء-قطروئیه(نصرکرمان661143"),
        ("661280", "عملیات آماده سازی،حفاری،استخراج،دپو،بارگیری و حمل و تخلیه ماده معدنی و باطله در معدن طلای قلقله سقز"),
        ("661188", "پروژه بارگیری و حمل باطله معدن 3 گل گهر(گهر زمین)"),
        ("661127", "پروژه معدن شماره 3 مجتمع گل گهر سیرجان(گوهرزمین)661127"),
        ("661277", "احداث خیابان اطراف ساختمان رستوران سایت شرکت معدنی و صنعتی گهرزمین"),
        ("661289", "تکمیل فاز دوم پروژه احداث معابر داخلی، کانال های دفع آب های سطحی و محوطه سازی سایت سیرجان"),
        ("661268", "مسیر سازی انتقال اب محدوده نهبندان تا سر بیشه (قرارداد01-45)"),
        ("661284", "پروژه عملیات اجرای پروژه های راه سازی و روکش آسقالت تعدادی از خیابان های شهر سیرجان فاز دوم(بخش اول)"),
        ("661242", "بانک ماشین الات"),
    ]
]

REGISTERED = {
    "چنگوله": "661279", "دفتر مرکزی": "661070", "دفترمرکزی": "661070", "راور": "661278", "راور دیهوک": "661278",
    "زرند": "661285", "زرند سیریز": "661285", "سایت گردشگری باغی جگین": "661287", "سهراب": "661283",
    "سیرجان قطروئیه": "661265", "طلای کردستان": "661280", "گهر زمین": "661289", "گهرزمین": "661289", "معدن 3": "661188",
    "نهبندان": "661268", "آسفالت معابر سیرجان": "661284",
}


@pytest.mark.parametrize(
    "name,code",
    [
        ("گهر زمین", "661289"), ("گهر\u200cزمین", "661289"), ("گهر زميـن", "661289"),  # glued / ZWNJ / ي + tatweel
        ("چنگول", "661279"), ("نهبندن", "661268"), ("سیرجان قطرویه", "661265"), ("سیرجان-قطروئیه", "661265"),
        ("زرند-سیریز", "661285"), ("پروژه زرند", "661285"), ("طلا کردستان", "661280"), ("سهرب", "661283"),
        ("سایت گردشگری جگین", "661287"),
    ],
)
def test_fuzzy_mapping_resolves_variants_of_registered_names(name, code):
    match = pm.fuzzy_mapping_match(name, REGISTERED)
    assert match.resolved and match.code == code, (name, match)


def test_fuzzy_mapping_normalization_difference_is_not_a_fuzzy_flag():
    assert pm.fuzzy_mapping_match("گهر\u200cزمین", REGISTERED).score == 1.0  # compact-equal → no `project_fuzzy`
    assert pm.fuzzy_mapping_match("چنگول", REGISTERED).score < 1.0


@pytest.mark.parametrize("name", ["معدن 4", "معدن 5", "زرن", "چنگ", "نهبند", "پروژه ناشناس"])
def test_fuzzy_mapping_guards_numbers_and_short_names(name):
    assert not pm.fuzzy_mapping_match(name, REGISTERED).resolved


def test_fuzzy_mapping_different_codes_is_ambiguous_same_code_is_not():
    match = pm.fuzzy_mapping_match("سیرجان", REGISTERED)  # «سیرجان قطروئیه» vs «آسفالت معابر سیرجان»
    assert match.status == "ambiguous" and {c.code for c in match.candidates} == {"661265", "661284"}
    assert pm.fuzzy_mapping_match("گهر زمین", REGISTERED).resolved  # two spellings, ONE code


@pytest.mark.parametrize(
    "name,code,status",
    [
        ("چنگوله", "661279", "found"), ("راور", "661278", "found"),  # «راور» must not hit «فرآورش»
        ("راور دیهوک", "661278", "found"), ("زرند", "661285", "found"), ("سهراب", "661283", "found"),
        ("نهبندان", "661268", "found"), ("معدن 3", "661188", "found"),  # contiguous «معدن 3» beats loose tokens
        ("سایت گردشگری باغی جگین", "661287", "found"),  # all tokens, not contiguous
        ("طلای کردستان", "661280", "suggested"),  # only partial coverage → never applied
    ],
)
def test_search_centers_tiers(name, code, status):
    match = pm.search_centers(name, CENTERS)
    assert (match.status, match.code) == (status, code), match


def test_search_centers_owner_name_is_ambiguous_never_guessed():
    """«گهر زمین» is the client's name: it appears inside unrelated project titles, the true 661289 title has
    no such text at all. The ladder must refuse to pick (the answer only lives in the registered mapping)."""
    match = pm.search_centers("گهر زمین", CENTERS)
    assert match.status == "ambiguous" and not match.needs_activity
    assert {c.code for c in match.candidates} >= {"661188", "661277"} and match.code is None


def test_identical_titles_tie_broken_by_recent_activity_only():
    tie = pm.search_centers("دفتر مرکزی", CENTERS)
    assert tie.status == "ambiguous" and tie.needs_activity
    won = pm.apply_activity(tie, {"661070": 2301, "661254": 1})
    assert won.resolved and won.code == "661070"
    still = pm.apply_activity(tie, {"661070": 30, "661254": 20})  # no dominance → human decides
    assert still.status == "ambiguous"
    low = pm.apply_activity(tie, {"661070": 5, "661254": 0})  # dominant but below the minimum volume
    assert low.status == "ambiguous"


def test_numeric_tokens_must_match_in_search():
    assert pm.search_centers("معدن 4", CENTERS).status == "none"


def test_project_key_unifies_arabic_variants():
    assert pm.project_key("آسفالت  معابر") == pm.project_key("اسفالت معابر")
    assert pm.project_key("زمىن ھ") == pm.project_key("زمین ه")
