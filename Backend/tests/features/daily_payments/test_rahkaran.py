"""Rahkaran layer with a stubbed executor: in-run cache, matching ladder, sheba regex, LLM validation."""

import pytest
from decimal import Decimal

from app.features.daily_payments import rahkaran


class _ScriptedProvider:
    """Pattern of `_ScriptedLLMProvider`: no test ever reaches a real LLM."""

    def __init__(self, content: str):
        self.content = content

    async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
        return {"content": self.content, "tool_calls": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


@pytest.fixture
def stubbed_select(monkeypatch):
    """Replaces the raw SELECT runner; returns a handle recording every executed SQL."""
    calls: list[tuple[str, tuple]] = []

    async def _noop_query(sql, params=(), max_rows=2000):
        return []

    def install(rows_by_marker: dict[str, list[dict]]):
        async def fake_query(sql, params=(), max_rows=2000):
            calls.append((sql, params))
            for marker, rows in rows_by_marker.items():
                if marker in sql:
                    return rows
            return []

        monkeypatch.setattr(rahkaran, "_query", fake_query)

    install({})
    return {"calls": calls, "install": install}


# ------------------------------------------------------------------- reader + cache

CANDIDATE_ROWS = [
    {"dl_code": "251001", "dl_title": "عباس جهاندار ملک آبادی", "dl_category": "شخص حقیقی"},
    {"dl_code": "251002", "dl_title": "جواد آرین خواه", "dl_category": "شخص حقیقی"},
    {"dl_code": "661001", "dl_title": "شرکت پهنه آسمان نصر", "dl_category": "شرکت/سازمان"},
]

BALANCE_ROWS = [
    {"counterparty_dl_code": "251001", "sl_code": "211238", "total_debit": 8000000, "total_credit": 3000000, "balance_net_debit": 5000000},
    {"counterparty_dl_code": "251001", "sl_code": "211001", "total_debit": 0, "total_credit": 0, "balance_net_debit": 0},
]


@pytest.mark.asyncio
async def test_candidates_and_balances_cached_within_one_reader(stubbed_select):
    stubbed_select["install"](
        {"FROM ai.dl_accounts": CANDIDATE_ROWS, "FROM ai.counterparty_balances": BALANCE_ROWS}
    )
    reader = rahkaran.RahkaranReader()

    first = await reader.candidates()
    second = await reader.candidates()
    assert first is second  # one query per run, however many rows share it
    assert {c.dl_code for c in first} == {"251001", "251002", "661001"}

    balances = (await reader.balances_many(["251001"], ["211238", "211001", "211002", "111904"]))["251001"]
    assert balances["211238"].net == Decimal("5000000")
    assert balances["211001"].net == Decimal("0")
    await reader.balances_many(["251001"], ["211238", "211001", "211002", "111904"])  # cached

    select_calls = [sql for sql, _params in stubbed_select["calls"]]
    assert sum("ai.dl_accounts" in sql for sql in select_calls) == 1
    assert sum("ai.counterparty_balances" in sql for sql in select_calls) == 1
    for sql, params in stubbed_select["calls"]:
        assert sql.count("%s") == len(params), (sql, params)  # every placeholder is bound
    assert all("251001" in params for sql, params in stubbed_select["calls"] if "counterparty" in sql)


@pytest.mark.asyncio
async def test_names_never_reach_sql(stubbed_select):
    """Only dl codes coming out of the DB are bound; the raw person name never appears in SQL."""
    stubbed_select["install"]({"FROM ai.dl_accounts": CANDIDATE_ROWS})
    reader = rahkaran.RahkaranReader()
    await reader.candidates()
    for _sql, params in stubbed_select["calls"]:
        assert params == () or all("جهاندار" not in str(p) for p in params)


def test_sql_placeholder_count_matches_params():
    """pymssql fails on placeholder/param mismatch — every `%s` must be bound (regression guard)."""
    targets = ["211238", "211001", "211002", "111904"]
    codes = ["251001", "251002"]
    balances_sql = rahkaran.SQL_BALANCES_MANY.format(code_ph=rahkaran._in_placeholders(codes), sl_ph=rahkaran._in_placeholders(targets))
    assert balances_sql.count("%s") == len(codes) + len(targets) == len((*codes, *targets))
    lines_sql = rahkaran.SQL_SHEBA_LINES_MANY.format(code_ph=rahkaran._in_placeholders(codes), top=5)
    assert lines_sql.count("%s") == len(codes)  # only the IN list; patterns are fixed literals
    evidence_sql = rahkaran.SQL_NAME_EVIDENCE.format(top=15, conditions=" AND ".join(["CHARINDEX(%s, x) > 0"] * 3))
    assert evidence_sql.count("%s") == 3
    activity_sql = rahkaran.SQL_PROJECT_ACTIVITY.format(code_ph=rahkaran._in_placeholders(codes))
    assert activity_sql.count("%s") == len(codes) + 1  # candidate codes + the contract code
    assert "%s" not in rahkaran.SQL_PERSON_DL_ACCOUNTS  # whole-table fetch, no params


# ------------------------------------------------------------------- matching ladder (R11)

def _candidates() -> list[rahkaran.DlCandidate]:
    return [
        rahkaran.DlCandidate("251001", "عباس جهاندار ملک آبادی"),
        rahkaran.DlCandidate("251002", "جواد آرین خواه"),
        rahkaran.DlCandidate("251003", "سعید غفاری غروند"),
        rahkaran.DlCandidate("251004", "غفاری سعید مقدم"),
        rahkaran.DlCandidate("661001", "شرکت پهنه آسمان نصر"),
    ]


def test_ladder_exact_and_arabic_variants():
    candidates = _candidates()
    outcome = rahkaran.match_person("جواد آرین خواه", "جواد آرین خواه", candidates, {})
    assert (outcome.level4_code, outcome.source) == ("251002", "exact")

    # ي→ی and ك→ک normalization makes Arabic-typed input an exact hit (service stores the normalized name).
    outcome = rahkaran.match_person("شركت پهنه آسمان نصر", "شركت پهنه آسمان نصر", candidates, {})
    assert (outcome.level4_code, outcome.source) == ("661001", "exact")


def test_ladder_alias_first():
    candidates = _candidates()
    aliases = {"جواد آرین خواه": rahkaran.DlCandidate("259999", "جواد آریان‌خواه (alias)")}
    outcome = rahkaran.match_person("جواد آرین خواه", "جواد آرین خواه", candidates, aliases)
    assert (outcome.level4_code, outcome.source) == ("259999", "alias")


def test_ladder_fuzzy_single_candidate_auto_with_flag():
    # Missing dot (آ→ا): compact edit distance 1 → single candidate, auto with flag.
    single = [rahkaran.DlCandidate("251009", "میثم زیدآبادی")]
    outcome = rahkaran.match_person("میثم زیدابادی", "میثم زیدابادی", single, {})
    assert (outcome.level4_code, outcome.source, outcome.fuzzy) == ("251009", "fuzzy", True)


def test_ladder_fuzzy_token_swap_word_ratio():
    # Token order swap (party_duplicates scenario): token-sorted ratio 1.0 → fuzzy, never exact.
    single = [rahkaran.DlCandidate("251010", "سعید غفاری غروند")]
    outcome = rahkaran.match_person("غفاری سعید غروند", "غفاری سعید غروند", single, {})
    assert (outcome.level4_code, outcome.source, outcome.fuzzy) == ("251010", "fuzzy", True)


def test_ladder_full_token_coverage_is_fuzzy():
    # All input tokens present + overall similarity above the noise guard → single candidate, flagged.
    outcome = rahkaran.match_person("غفاری سعید", "غفاری سعید", [rahkaran.DlCandidate("251010", "سعید غفاری غروند")], {})
    assert (outcome.level4_code, outcome.source, outcome.fuzzy, outcome.reason) == ("251010", "fuzzy", True, "coverage")


def test_head_without_parenthetical_is_exact():
    # Rahkaran stores «نام (توضیح کسب‌وکار)» — the head without the descriptor must match exactly.
    single = [rahkaran.DlCandidate("204629", "عباس جهاندار ملک آبادی (خدمات مکانیکی سیار هپکو سیستم)")]
    outcome = rahkaran.match_person("عباس جهاندار ملک آبادی", "عباس جهاندار ملک آبادی", single, {})
    assert (outcome.level4_code, outcome.source) == ("204629", "exact")


def test_prefix_head_is_fuzzy():
    # Rahkaran appended an extra surname word: the input is a prefix of the head → single fuzzy candidate.
    single = [rahkaran.DlCandidate("204218", "منصور لطفعلی زاده بیدخوانی (بارنامه)")]
    outcome = rahkaran.match_person("منصور لطفعلی زاده", "منصور لطفعلی زاده", single, {})
    assert (outcome.level4_code, outcome.source, outcome.fuzzy, outcome.reason) == ("204218", "fuzzy", True, "prefix")


def test_containment_matches_glued_and_shortened_names():
    # File name glued/split differently from the stored title — compact containment resolves it:
    # «رضاخانی-شمس الدینی» is a joint account stored as «مهدی رضا خانی-اصغر شمس الدینی» (real dl 200153):
    # «رضاخانی» = «رضا»+«خانی» adjacent join → bigram coverage.
    single = [rahkaran.DlCandidate("200153", ". مهدی رضا خانی-اصغر شمس الدینی")]
    outcome = rahkaran.match_person("رضاخانی-شمس الدینی", "رضاخانی شمس الدینی", single, {})
    assert (outcome.level4_code, outcome.source, outcome.reason) == ("200153", "fuzzy", "coverage")

    # «محمد مهدی ولی نژاد» vs «محمدمهدی ولی نژادعرب (پمپ انتقال بتن ولی نژاد عرب)»
    single = [rahkaran.DlCandidate("204597", "محمدمهدی ولی نژادعرب (پمپ انتقال بتن ولی نژاد عرب)")]
    outcome = rahkaran.match_person("محمد مهدی ولی نژاد", "محمد مهدی ولی نژاد", single, {})
    assert (outcome.level4_code, outcome.source, outcome.reason) == ("204597", "fuzzy", "containment")


def test_two_token_subset_coverage_is_allowed():
    # 2-token names CAN full-token-coverage-match (the dual-name tanhoh case) — containment stays
    # rejected for short compacts, but the token-subset signal is what finds joint accounts.
    single = [rahkaran.DlCandidate("200153", ". مهدی رضا خانی-اصغر شمس الدینی")]
    outcome = rahkaran.match_person("رضا خانی", "رضا خانی", single, {})
    assert (outcome.level4_code, outcome.source, outcome.reason) == ("200153", "fuzzy", "coverage")


def test_shortlist_ranks_coverage_first():
    candidates = [
        rahkaran.DlCandidate("201016", "عباس اله آبادی نسب"),
        rahkaran.DlCandidate("204629", "عباس جهاندار ملک آبادی (خدمات مکانیکی سیار هپکو سیستم)"),
    ]
    shortlist = rahkaran.fuzzy_candidates("عباس جهاندار ملک آبادی", candidates)
    assert shortlist[0].dl_code == "204629"  # coverage 4/4 beats the partial lookalike


def test_duplicate_titles_are_ambiguous_not_automatic():
    candidates = [
        rahkaran.DlCandidate("251001", "حسن شجاعی"),
        rahkaran.DlCandidate("251050", "حسن شجاعی"),  # two dl codes, same title
    ]
    outcome = rahkaran.match_person("حسن شجاعی", "حسن شجاعی", candidates, {})
    assert outcome.level4_code is None  # confirmed: no automatic multi-candidate matching
    # The ambiguous pool is carried for project-activity disambiguation / the user's decision.
    assert {c.dl_code for c, _reason in outcome.ambiguous} == {"251001", "251050"}


@pytest.mark.asyncio
async def test_llm_suggestion_validated_against_candidates(monkeypatch):
    shortlist = _candidates()[:3]
    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _ScriptedProvider("سعید غفاری غروند"))
    suggestion = await rahkaran.llm_suggest_person("غفاری سعید", "غفاری سعید", shortlist)
    assert suggestion == ("251003", "سعید غفاری غروند")


@pytest.mark.asyncio
async def test_llm_suggestion_rejects_unknown_title_and_refusal(monkeypatch):
    shortlist = _candidates()[:3]
    for answer in ("یک نفر دیگر", "251003", "NOTHING", ""):
        monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda a=answer: _ScriptedProvider(a))
        assert await rahkaran.llm_suggest_person("غفاری سعید", "غفاری سعید", shortlist) is None


# ------------------------------------------------------------------- sheba extraction (R10)

SHEBA = "IR120570000000123456789012"  # IR + exactly 24 digits
_SHEBA_DIGITS = SHEBA[2:]
_SHEBA_DASHED = "-".join(_SHEBA_DIGITS[i : i + 4] for i in range(0, len(_SHEBA_DIGITS), 4))
_SHEBA_FA = _SHEBA_DIGITS.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def test_sheba_regex_finds_clean_and_dirty_strings():
    texts = [
        "پرداخت نقدی",
        f"واریز به حساب شماره شبا IR{_SHEBA_DASHED} به نام شخص",
        f"IR {_SHEBA_DIGITS} دوم",
    ]
    assert rahkaran.extract_sheba_regex(texts) == SHEBA


def test_sheba_regex_persian_digits_and_nothing():
    assert rahkaran.extract_sheba_regex([f"شبا IR{_SHEBA_FA}"]) == SHEBA
    assert rahkaran.extract_sheba_regex(["بدون شبا", "IR123"]) is None
    assert rahkaran.extract_sheba_regex([]) is None


def test_format_sheba_display_form():
    # IR + 2 digits, then dash-separated groups of 4, final group of 2 (Rahkaran display convention)
    assert rahkaran.format_sheba(SHEBA) == "IR12-0570-0000-0012-3456-7890-12"


def test_normalize_sheba_manual_entry():
    assert rahkaran.normalize_sheba(f" ir{_SHEBA_DIGITS} ") == SHEBA
    assert rahkaran.normalize_sheba("IR12345") is None


@pytest.mark.asyncio
async def test_llm_sheba_output_revalidated_by_regex(monkeypatch):
    texts = ["شرح بدون شبا واضح"]
    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _ScriptedProvider("IR " + " ".join(_SHEBA_DIGITS[i:i+4] for i in range(0, len(_SHEBA_DIGITS), 4))))
    assert await rahkaran.extract_sheba_llm(texts) == SHEBA

    # Model hallucinating an invalid string → rejected (sheba stays empty + flag).
    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _ScriptedProvider("نمیدانم شبا IR99 است"))
    assert await rahkaran.extract_sheba_llm(texts) is None
