"""Spoken-name search: STT damage (spacing, dropped letters, skipped middle words) must still find the real account."""

from app.features.daily_expenses import skeleton as sk

CHART = [
    ("204030", "محمد محسن بیگی - صادق دولت کردستانی"),
    ("205205", "محمدحسین ضیاءالدینی دشتخاکی - محمدرضا دولت کردستانی"),
    ("204500", "محمدحسین ضیاءالدینی دشتخاکی - رحیم سلطانی"),
    ("204060", "حامد کریمی - علی شهابی"),
    ("250350", "مهدی نظریان - محمدصالح عباسلو"),
    ("200201", "صادق دولت کردستانی"),
    ("203411", "ابوذر عبدی"),
]
HOLDERS = {"204030", "205205", "204500", "204060", "250350"}


def codes(query, **kw):
    return [h.code for h in sk.search(query, CHART, prefer=HOLDERS, **kw)]


def test_chain_match_survives_spacing_and_skipped_middle_words():
    for q in ("ضیاء الدینی - کردستانی", "ضیا الدینی کردستانی", "ضیاءالدین کردستانی", "ضیاءالدینی-کردستانی"):
        assert [c for c, t in CHART if sk.chain_match(q, t)] == ["205205"], q
    assert [c for c, t in CHART if sk.chain_match("ک ری می شا هابی", t)] == ["204060"]
    assert [c for c, t in CHART if sk.chain_match("نظریان عباسلو", t)] == ["250350"]


def test_chain_match_is_not_a_free_for_all():
    assert not any(sk.chain_match("علی", t) for _c, t in CHART)  # too short to mean anything
    assert not any(sk.chain_match("سلطانی ضیا الدینی", t) for _c, t in CHART)  # words must come in order
    assert not any(sk.chain_match("حسین رضایی", t) for _c, t in CHART)


def test_search_finds_the_intact_word_and_ranks_holders_first():
    # the real garbled sample: only «کردستانی» is intact — the search still returns the plausible accounts, holders first
    found = codes("ضء د نی کردستانی")
    assert set(found) == {"204030", "205205", "200201"}
    assert found.index("205205") < found.index("200201") and found.index("204030") < found.index("200201")


def test_search_scoring_orders_whole_word_above_partial():
    assert codes("ابوذر")[0] == "203411"
    assert codes("سلطانی") == ["204500"]
    assert codes("") == [] and codes("ب") == []


def test_fuzzy_project_search_handles_long_titles_and_mangled_names():
    projects = [("661285", "(پیمان 18373) احداث و بهسازی باند دوم زرند-سیریز"), ("661279", "معدن چنگوله"), ("661010", "عمومی")]
    assert [h.code for h in sk.search("زرنسریز", projects, min_score=2, fuzzy=True)] == ["661285"]
    assert sk.search("زرنسریز", projects, min_score=2) == []  # without fuzzy the mangled name finds nothing
    assert [h.code for h in sk.search("چنگله", projects, min_score=2, fuzzy=True)] == ["661279"]
