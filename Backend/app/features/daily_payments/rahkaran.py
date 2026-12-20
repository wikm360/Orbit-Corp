"""Rahkaran data access + person-name matching ladder + sheba extraction.

Connection rules are the module's hard constraints (conventions / known-issues):
- only the existing read-only login via `db_connector.executor._connect` (never a second connection config),
- fixed SELECTs on `ai.*`; the person name never enters SQL — candidates are fetched once and matched in
  Python, and only dl_codes that came out of the database are bound as parameters,
- pymssql is synchronous → run in `asyncio.to_thread`, capped by `DP_QUERY_TIMEOUT_SECONDS` and row caps.

The matching ladder (confirmed rule R11): alias → exact → single-candidate fuzzy → LLM *suggestion*
(LLM output is validated against DB candidates and never applied without the user's confirmation in the
preview; it never produces codes or amounts). Sheba (R10): regex first, then an LLM extraction that is
re-validated by the same regex — otherwise the sheba stays empty with a `sheba_missing` flag.

Real-world title shape matters: Rahkaran stores persons as «نام (توضیح کسب‌وکار)» — e.g.
«عباس جهاندار ملک آبادی (خدمات مکانیکی سیار هپکو سیستم)». So besides the raw title we match against the
**head** (title with the parenthetical descriptor stripped), and the fuzzy rung accepts a prefix or a
full-token-coverage hit — always single-candidate only, always flagged for the user's confirmation.
Per-run Rahkaran reads are bulk (one query for all persons) and the LLM assists run concurrently with
thinking disabled: they are tiny classification answers and thinking was measured at ~9s per call.
"""

import asyncio
import re
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher

from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.core.text_normalization import norm_key
from app.features.db_connector import executor as db_executor

# ai.dl_accounts: persons (DLTypeRef=1) and companies (DLTypeRef=2); is_active = the Rahkaran State column.
SQL_PERSON_DL_ACCOUNTS = """
SELECT dl_code, dl_title, dl_category
FROM ai.dl_accounts
WHERE dl_type_id IN (1, 2) AND is_active = 1
"""
# ai.counterparty_balances: standing balance per (party, moein) — closed years are zeroed and carried by
# the opening voucher, so this IS the current balance the accountant reasons about (R7). Bulk: one query
# for every matched person of the batch.
SQL_BALANCES_MANY = """
SELECT counterparty_dl_code, sl_code, total_debit, total_credit, balance_net_debit
FROM ai.counterparty_balances
WHERE counterparty_dl_code IN ({code_ph}) AND sl_code IN ({sl_ph})
"""
# ai.ledger_lines: for sheba extraction (R10) we scan the WHOLE history of the person but only lines that
# actually carry a sheba ('شبا' keyword or an 'IR' fragment) — the newest-N scan missed shebas recorded in
# older vouchers (real case: هادی کریمی had the sheba 5+ vouchers back). Fixed literals only, no params for
# the patterns; TOP-per-group via ROW_NUMBER so one query serves the whole batch.
SQL_SHEBA_LINES_MANY = """
SELECT counterparty_dl_code, line_description, voucher_description
FROM (
    SELECT counterparty_dl_code, line_description, voucher_description,
           ROW_NUMBER() OVER (PARTITION BY counterparty_dl_code
                              ORDER BY voucher_date DESC, voucher_sequence DESC, line_id DESC) AS rn
    FROM ai.ledger_lines
    WHERE counterparty_dl_code IN ({code_ph}) AND is_valid_for_reports = 1
      AND (CHARINDEX(N'شبا', line_description + ' ' + voucher_description) > 0
           OR line_description LIKE N'%IR%' OR voucher_description LIKE N'%IR%')
) ranked
WHERE rn <= {top}
"""
# Project-activity disambiguation: for AMBIGUOUS name candidates, which of them actually has vouchers on
# THIS row's project (contract dl 66xxxx)? Real case: two different «حسن شجاعی» accounts, only one of them
# has lines on زرند-سیریز (661285) — the unique active candidate wins. One bulk query for all candidates.
SQL_PROJECT_ACTIVITY = """
SELECT l.counterparty_dl_code, COUNT_BIG(*) AS hits,
       MIN(c.jalali_date) AS first_seen, MAX(c.jalali_date) AS last_seen
FROM ai.ledger_lines l JOIN ai.calendar c ON c.gregorian_date = l.voucher_date
WHERE l.counterparty_dl_code IN ({code_ph}) AND l.contract_dl_code = %s AND l.is_valid_for_reports = 1
GROUP BY l.counterparty_dl_code
"""
# Recent (12 months) voucher volume per contract cost-center — only used to break ties between centers with
# IDENTICAL titles («دفتر مرکزی» 661070 vs its near-dead duplicate 661254).
SQL_PROJECT_RECENT_ACTIVITY = """
SELECT l.contract_dl_code, COUNT_BIG(*) AS hits
FROM ai.ledger_lines l
WHERE l.contract_dl_code IN ({code_ph}) AND l.is_valid_for_reports = 1
  AND l.voucher_date >= DATEADD(month, -12, GETDATE())
GROUP BY l.contract_dl_code
"""
# Project (contract cost-center) candidates for auto-resolving unmapped project names: dl_accounts with
# dl_type 4 and code 66xxx — the same 66xxxx codes the level-5 column expects. Titles are long descriptors
# (like person titles), so the same head/containment/coverage signals resolve them.
SQL_PROJECT_CENTERS = """
SELECT dl_code, dl_title
FROM ai.dl_accounts
WHERE dl_type_id = 4 AND dl_code LIKE '66%' AND is_active = 1
"""
# Petty-cash custodian accounts (تنخواه‌گردان): the semantic view lists every dl account that is a
# tanhoh holder — payments to them book on DP_TANHOH_MOEIN (111003), never the 211/111904 flow.
SQL_TANHOH_CODES = """
SELECT counterparty_dl_code
FROM ai.petty_cash_balances
WHERE counterparty_dl_code IS NOT NULL
"""
# Voucher-description evidence for unmatched names: which counterparties appear on vouchers that mention
# this name (e.g. the joint account «رضاخانی-شمس الدینی» → dl 200153 «مهدی رضا خانی-اصغر شمس الدینی»,
# thousands of vouchers). ~10s per name over the 700k-row table — run only for the few unmatched rows,
# inside the background job. Patterns are bound parameters; the counterparty dimension must be present.
SQL_NAME_EVIDENCE = """
SELECT TOP {top} l.counterparty_dl_code, MAX(l.counterparty_name) AS counterparty_name, COUNT_BIG(*) AS hits
FROM ai.ledger_lines l
WHERE l.counterparty_dl_code IS NOT NULL AND {conditions}
GROUP BY l.counterparty_dl_code
ORDER BY COUNT_BIG(*) DESC
"""

FUZZY_RATIO_THRESHOLD = 0.9
FUZZY_EDIT_THRESHOLD = 2
FUZZY_COVERAGE_RATIO = 0.75  # token-subset hits must still look similar overall (blocks generic-token noise)
MIN_PREFIX_TOKENS = 2  # «شرکت» alone must not prefix-match every company
MIN_COMPACT_LENGTH = 8  # containment needs a reasonably long name (8+ chars compact) to mean anything
# dl_accounts (persons + companies) is fetched whole for the matching ladder; the real company has 7k+ rows.
_MAX_DL_ACCOUNTS = 20000
_PAREN_RE = re.compile(r"\([^)]*\)")
_SHEBA_RE = re.compile(r"IR\d{24}", re.IGNORECASE)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SHEBA_JUNK_RE = re.compile(r"[\s\u200c\-_.]")

PERSON_MATCH_SYSTEM = (
    "تو یک دستیار تطبیق نام در سیستم حسابداری هستی. ورودی یک نام ردیف پرداخت و چند نامزد از دیتابیس است. "
    "عنوان نامزدها ممکن است توضیح اضافه در پرانتز یا کلمه بعد از نام داشته باشد؛ اگر بخش نامِ یک نامزد "
    "قطعاً همان شخص/شرکت ورودی است، عیناً عنوان کامل همان نامزد را برگردان. "
    "در صورت تردید یا عدم تطابق فقط کلمه NOTHING را بنویس. هیچ کد یا مبلغی تولید نکن."
)
SHEBA_EXTRACT_SYSTEM = (
    "از متن شرح سندهای حسابداری، شماره شبا (۲۶ کاراکتر، شروع با IR) را استخراج کن. "
    "فقط خود رشته شبا را بدون هیچ متن اضافه‌ای بنویس؛ اگر شبا وجود ندارد فقط NOTHING را بنویس."
)


def get_match_llm_provider():
    """Provider for the name/sheba assists: thinking is pure latency here (tiny classification answers),
    so this module disables it independently of the global `LLM_DISABLE_THINKING` (pattern: get_sql_llm_provider)."""
    from app.providers.llm_provider import OpenAICompatibleLLMProvider

    settings = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=settings.llm_api_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        disable_thinking=settings.dp_llm_disable_thinking,
        strip_tags=settings.llm_strip_content_tags,
    )


@dataclass
class DlCandidate:
    dl_code: str
    dl_title: str
    title_norm: str = ""  # precomputed at fetch: normalized full title
    head_norm: str = ""  # normalized title WITHOUT the parenthetical descriptor («نام (توضیح)» → «نام»)
    dl_category: str | None = None
    tokens: frozenset[str] = field(default_factory=frozenset)
    bigrams: frozenset[str] = field(default_factory=frozenset)  # adjacent title-token joins («رضا»+«خانی»)

    def __post_init__(self) -> None:
        if not self.title_norm:
            self.title_norm = norm_key(self.dl_title)
        if not self.head_norm:
            self.head_norm = norm_key(_PAREN_RE.sub(" ", self.dl_title)).strip()
        if not self.tokens:
            self.tokens = frozenset(self.title_norm.split())
        if not self.bigrams:
            parts = self.title_norm.split()
            self.bigrams = frozenset(a + b for a, b in zip(parts, parts[1:]))


@dataclass
class MatchOutcome:
    level4_code: str | None = None
    matched_name: str | None = None
    source: str = "unmatched"  # alias | exact | fuzzy | unmatched
    fuzzy: bool = False
    reason: str | None = None  # why the fuzzy rung passed (ratio | edit | prefix | coverage) — for the job log
    suggestion: tuple[str, str] | None = None  # (dl_code, title) proposed by the LLM — never auto-applied
    # Multi-candidate ambiguity: the passing candidates (and why) are carried so the job layer can try
    # project-activity disambiguation / show them to the user instead of silently dropping the match.
    ambiguous: list[tuple[DlCandidate, str]] = field(default_factory=list)


@dataclass
class MoeinBalance:
    sl_code: str
    total_debit: Decimal
    total_credit: Decimal
    net: Decimal


def _run_select(sql: str, params: tuple = (), max_rows: int = 2000) -> tuple[list[str], list[list]]:
    """One parameterized SELECT over the shared read-only connection config (see module docstring)."""
    conn = db_executor._connect()  # noqa: SLF001 - single connection definition on purpose
    try:
        cur = conn.cursor()
        cur.execute("SET ROWCOUNT %d" % (int(max_rows) + 1))
        cur.execute(sql, params)
        columns = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(max_rows + 1)[:max_rows]
        return columns, rows
    except db_executor.pymssql.Error as exc:
        readable, _timeout = db_executor._clean_pymssql_error(exc)
        raise db_executor.DbExecutionError(readable) from exc
    finally:
        conn.close()


async def _query(sql: str, params: tuple = (), max_rows: int = 2000) -> list[dict]:
    settings = get_settings()
    try:
        columns, rows = await asyncio.wait_for(
            asyncio.to_thread(_run_select, sql, params, max_rows), timeout=settings.dp_query_timeout_seconds
        )
    except asyncio.TimeoutError as exc:
        raise BadRequestError("Rahkaran query timed out") from exc
    except db_executor.DbExecutionError as exc:
        raise BadRequestError(f"Rahkaran query failed: {exc.message}") from exc
    except Exception as exc:  # connection refused / DNS — never surface a raw driver traceback as 500
        raise BadRequestError(f"Could not reach the accounting database: {type(exc).__name__}") from exc
    return [dict(zip(columns, row)) for row in rows]


def _in_placeholders(values: list[str]) -> str:
    return ", ".join(["%s"] * len(values))


class RahkaranReader:
    """Per-run facade with an in-run cache; bulk reads serve the whole batch in one query each."""

    def __init__(self) -> None:
        self._candidates: list[DlCandidate] | None = None
        self._project_centers: list[DlCandidate] | None = None
        self._tanhoh_codes: set[str] | None = None
        self._balances: dict[str, dict[str, MoeinBalance]] = {}
        self._descriptions: dict[str, list[str]] = {}

    async def candidates(self) -> list[DlCandidate]:
        if self._candidates is None:
            # This company has 7k+ persons/companies: the cap must exceed the whole table, never silently truncate it.
            rows = await _query(SQL_PERSON_DL_ACCOUNTS, max_rows=_MAX_DL_ACCOUNTS)
            self._candidates = [
                DlCandidate(
                    dl_code=str(r["dl_code"]).strip(),
                    dl_title=str(r["dl_title"]).strip(),
                    dl_category=str(r["dl_category"]).strip() if r.get("dl_category") else None,
                )
                for r in rows
            ]
        return self._candidates

    async def balances_many(self, dl_codes: list[str], target_codes: list[str]) -> dict[str, dict[str, MoeinBalance]]:
        """Standing balance per (person, moein) for ALL matched persons in one query (R7)."""
        missing = [code for code in dl_codes if code not in self._balances]
        if missing:
            rows = await _query(
                SQL_BALANCES_MANY.format(code_ph=_in_placeholders(missing), sl_ph=_in_placeholders(target_codes)),
                (*missing, *target_codes),
                len(missing) * len(target_codes),
            )
            for r in rows:
                code = str(r["counterparty_dl_code"]).strip()
                sl = str(r["sl_code"]).strip()
                self._balances.setdefault(code, {})[sl] = MoeinBalance(
                    sl,
                    Decimal(str(r["total_debit"] or 0)),
                    Decimal(str(r["total_credit"] or 0)),
                    Decimal(str(r["balance_net_debit"] or 0)),
                )
        return {code: self._balances.get(code, {}) for code in dl_codes}

    async def tanhoh_codes(self) -> set[str]:
        """dl codes of petty-cash custodian accounts (تنخواه‌گردان), cached per run (~23 in the real DB)."""
        if self._tanhoh_codes is None:
            rows = await _query(SQL_TANHOH_CODES, max_rows=200)
            self._tanhoh_codes = {str(r["counterparty_dl_code"]).strip() for r in rows if r.get("counterparty_dl_code")}
        return self._tanhoh_codes

    async def project_centers(self) -> list[DlCandidate]:
        """Active 66xxxx contract cost-centers, cached per run — the search space for unmapped projects."""
        if self._project_centers is None:
            rows = await _query(SQL_PROJECT_CENTERS, max_rows=_MAX_DL_ACCOUNTS)
            self._project_centers = [
                DlCandidate(dl_code=str(r["dl_code"]).strip(), dl_title=str(r["dl_title"]).strip()) for r in rows
            ]
        return self._project_centers

    async def project_recent_activity(self, contract_codes: list[str]) -> dict[str, int]:
        """Last-12-month voucher count per contract cost-center (tie-breaker for identically-titled projects)."""
        if not contract_codes:
            return {}
        rows = await _query(
            SQL_PROJECT_RECENT_ACTIVITY.format(code_ph=_in_placeholders(contract_codes)),
            tuple(contract_codes),
            len(contract_codes),
        )
        return {str(r["contract_dl_code"]).strip(): int(r.get("hits") or 0) for r in rows}

    async def project_activity(self, dl_codes: list[str], contract_code: str) -> dict[str, dict]:
        """Voucher counts per candidate ON this row's project (contract dl code) — the ambiguity tiebreaker."""
        rows = await _query(
            SQL_PROJECT_ACTIVITY.format(code_ph=_in_placeholders(dl_codes)),
            (*dl_codes, contract_code),
            len(dl_codes),
        )
        activity: dict[str, dict] = {}
        for r in rows:
            code = str(r["counterparty_dl_code"]).strip()
            activity[code] = {
                "hits": int(r.get("hits") or 0),
                "first_seen": str(r.get("first_seen") or ""),
                "last_seen": str(r.get("last_seen") or ""),
            }
        return activity

    async def sheba_texts_many(self, dl_codes: list[str], limit: int = 5) -> dict[str, list[str]]:
        """Sheba-bearing descriptions of each person's whole history (R10) — one filtered query."""
        missing = [code for code in dl_codes if code not in self._descriptions]
        if missing:
            rows = await _query(
                SQL_SHEBA_LINES_MANY.format(code_ph=_in_placeholders(missing), top=int(limit)),
                tuple(missing),
                len(missing) * limit,
            )
            grouped: dict[str, list[str]] = {}
            for r in rows:
                code = str(r["counterparty_dl_code"]).strip()
                texts = grouped.setdefault(code, [])
                for column in ("line_description", "voucher_description"):
                    value = (r.get(column) or "").strip()
                    if value:
                        texts.append(value)
            for code in missing:
                self._descriptions[code] = grouped.get(code, [])
        return {code: self._descriptions.get(code, []) for code in dl_codes}


# ------------------------------------------------------------------ name matching (R11)


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > FUZZY_EDIT_THRESHOLD:
        return FUZZY_EDIT_THRESHOLD + 1
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _token_sorted(text: str) -> str:
    return " ".join(sorted(text.split()))


def _token_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, _token_sorted(a), _token_sorted(b)).ratio()


def compact(text: str) -> str:
    """Space/ZWNJ-free form: «محمدمهدی ولی نژادعرب» and «محمد مهدی ولی نژاد» compare equal-headed."""
    return text.replace(" ", "").replace("\u200c", "")


def fuzzy_reason(name_norm: str, candidate: DlCandidate) -> str | None:
    """Why the fuzzy rung accepts this candidate (None = it does not). Single-candidate enforcement happens
    in `match_person`; these are hard signals only:
    - token-sorted similarity ≥ 0.9 or compact edit distance ≤ 2 (the original confirmed thresholds),
    - the candidate head/title starts with the whole input name (Rahkaran appends a surname word or
      a parenthetical business descriptor: «منصور لطفعلی زاده» ⊑ «منصور لطفعلی زاده بیدخوانی (بارنامه)»),
    - every input token appears in the title and the remainder still looks similar (token-subset noise guard).
    """
    if not name_norm:
        return None
    name_tokens = name_norm.split()
    ratio = _token_ratio(name_norm, candidate.title_norm)
    if ratio >= FUZZY_RATIO_THRESHOLD:
        return "ratio"
    name_compact = compact(name_norm)
    if edit_distance(name_compact, compact(candidate.title_norm)) <= FUZZY_EDIT_THRESHOLD:
        return "edit"
    for base in (candidate.head_norm, candidate.title_norm):
        if base.startswith(name_norm) and len(name_tokens) >= MIN_PREFIX_TOKENS:
            return "prefix"
    if len(name_tokens) >= MIN_PREFIX_TOKENS and set(name_tokens) <= candidate.tokens:
        if _token_ratio(name_norm, candidate.title_norm) >= FUZZY_COVERAGE_RATIO:
            return "coverage"
    if len(name_tokens) >= MIN_PREFIX_TOKENS and set(name_tokens) <= (candidate.tokens | candidate.bigrams):
        # Full-token coverage (bigram-aware): every input token matches a title token OR a join of two
        # adjacent title tokens, regardless of the ratio guard — the descriptor words the candidate adds
        # («تنخواه حسین … محمد …», «… اصغر …») must not hide a joint/dual-name account. Real cases:
        # «رضاخانی-شمس الدینی» → «مهدی رضا خانی-اصغر شمس الدینی»، «غفاری-سعید» → «تنخواه-حسین غفاری-محمد سعید».
        return "coverage"
    if len(name_tokens) >= MIN_PREFIX_TOKENS and len(name_compact) >= MIN_COMPACT_LENGTH:
        # Compact containment (the file's name glued/shortened vs the stored title):
        # «رضاخانی شمس الدینی» ⊆ «مهدی رضا خانی-اصغر شمس الدینی»، «محمد مهدی ولی نژاد» ⊆ «محمدمهدی ولی نژادعرب (…)».
        for base in (candidate.head_norm, candidate.title_norm):
            if name_compact in compact(base):
                return "containment"
    return None


def match_person(name_raw: str, name_norm: str, candidates: list[DlCandidate], aliases: dict[str, DlCandidate]) -> MatchOutcome:
    """Ladder rungs 1–3 (deterministic). The LLM rung lives in `llm_suggest_person` — a proposal only."""
    name_norm = norm_key(name_norm)  # defensive: callers store normalized names already
    alias_hit = aliases.get(name_norm)
    if alias_hit:  # rung 1: a previously confirmed alias — automatic
        return MatchOutcome(alias_hit.dl_code, alias_hit.dl_title, source="alias")

    exact = [c for c in candidates if name_norm in (c.title_norm, c.head_norm)]
    if len(exact) == 1:  # rung 2: full title OR the head without the parenthetical descriptor
        return MatchOutcome(exact[0].dl_code, exact[0].dl_title, source="exact")
    if len(exact) > 1:  # duplicate titles → ambiguous pool (disambiguated by project activity downstream)
        return MatchOutcome(ambiguous=[(c, "exact") for c in exact])

    passing = [(c, reason) for c in candidates if c.title_norm != name_norm and (reason := fuzzy_reason(name_norm, c)) is not None]
    if len(passing) > 1:
        # Confirmed principle (party_duplicates): no automatic multi-candidate matching. ALL passing
        # candidates — strong (ratio/edit) and title-shape (prefix/coverage/containment) alike — form the
        # ambiguity pool: the job layer breaks the tie by voucher-mention counts / project activity, and
        # otherwise the user decides with the full picture (an edit≤2 coincidence like «غفاری-سعید» →
        # «غفاری مسعود» must not silently outrank the true joint account «تنخواه-حسین غفاری-محمد سعید»).
        return MatchOutcome(ambiguous=passing)
    if len(passing) == 1:  # rung 3: single candidate, hard threshold, flagged
        candidate, reason = passing[0]
        return MatchOutcome(candidate.dl_code, candidate.dl_title, source="fuzzy", fuzzy=True, reason=reason)
    return MatchOutcome()


def candidate_score(name_norm: str, candidate: DlCandidate) -> tuple[float, float]:
    """Ranking key for the LLM shortlist: token coverage first (the real titles are the input name plus a
    business descriptor), then overall similarity. «عباس جهاندار ملک آبادی» must outrank every
    partial-token lookalike."""
    name_tokens = name_norm.split()
    coverage = len(set(name_tokens) & candidate.tokens) / len(name_tokens) if name_tokens else 0.0
    return (coverage, _token_ratio(name_norm, candidate.title_norm))


def fuzzy_candidates(name_norm: str, candidates: list[DlCandidate], limit: int = 10) -> list[DlCandidate]:
    """Ranked short-list handed to the LLM for unmatched/ambiguous names (closest first)."""
    ranked = sorted(candidates, key=lambda c: candidate_score(name_norm, c), reverse=True)
    return ranked[:limit]


async def evidence_search(name_raw: str) -> list[tuple[DlCandidate, int]]:
    """Voucher-evidence fallback for unmatched names: counterparties whose vouchers literally mention this
    name (title/case-insensitive token ANDs). Ranked by hit count; the caller applies the same hard
    similarity signals before trusting it. Patterns are bound parameters — the raw name never enters SQL."""
    settings = get_settings()
    tokens = [t for t in norm_key(name_raw).split() if len(t) >= 3][:3]
    if len(tokens) < 2:
        return []
    conditions = " AND ".join(["CHARINDEX(%s, l.line_description + ' ' + l.voucher_description) > 0"] * len(tokens))
    rows = await _query(
        SQL_NAME_EVIDENCE.format(top=15, conditions=conditions),
        tuple(tokens),
        15,
    )
    results: list[tuple[DlCandidate, int]] = []
    for r in rows:
        code = r.get("counterparty_dl_code")
        title = (r.get("counterparty_name") or "").strip()
        if not code or not title:
            continue
        results.append((DlCandidate(dl_code=str(code).strip(), dl_title=title), int(r.get("hits") or 0)))
    _ = settings
    return results


async def llm_suggest_person(name_raw: str, name_norm: str, candidates: list[DlCandidate]) -> tuple[str, str] | None:
    """Rung 4: proposal only. The answer must equal exactly one candidate title (normalized) — else None."""
    if not candidates:
        return None
    listing = "\n".join(f"- {c.dl_title} ({c.dl_code})" for c in candidates[:10])
    messages = [
        {"role": "system", "content": PERSON_MATCH_SYSTEM},
        {"role": "user", "content": f"نام ردیف: {name_raw}\n\nنامزدها:\n{listing}\n\nپاسخ:"},
    ]
    result = await _complete_capped(messages)
    answer = (result.get("content") or "").strip().strip("`\"'")
    if not answer or "nothing" in answer.lower():
        return None
    answer_norm = norm_key(answer)
    for candidate in candidates[:10]:
        if candidate.title_norm == answer_norm:
            return candidate.dl_code, candidate.dl_title
    return None


async def llm_suggest_many(
    requests: list[tuple[str, str, list[DlCandidate]]], concurrency: int | None = None
) -> list[tuple[str, str] | None]:
    """Rung 4 for many rows at once — the provider is called concurrently (each call is a slow round-trip)."""
    if not requests:
        return []
    settings = get_settings()
    semaphore = asyncio.Semaphore(concurrency or settings.dp_llm_concurrency)

    async def one(item: tuple[str, str, list[DlCandidate]]):
        name_raw, name_norm, shortlist = item
        async with semaphore:
            try:
                return await llm_suggest_person(name_raw, name_norm, shortlist)
            except Exception:  # one failed suggestion never breaks the run — the row stays for the user
                return None

    return list(await asyncio.gather(*(one(item) for item in requests)))


# ------------------------------------------------------------------ sheba extraction (R10)

# Iranian IBAN bank codes by digits 4–5 of the sheba (i.e. the last two digits of the 3-digit bank
# code right after the two check digits) — the accountant's mapping table.
BANK_CODES = {
    "11": "صنعت و معدن", "12": "ملت", "13": "رفاه کارگران", "14": "مسکن", "15": "سپه",
    "16": "کشاورزی", "17": "ملی", "18": "تجارت", "19": "صادرات", "20": "توسعه صادرات",
    "21": "پست بانک", "22": "توسعه تعاون", "52": "قوامین", "53": "کارآفرین", "54": "پارسیان",
    "55": "اقتصاد نوین", "56": "سامان", "57": "پاسارگاد", "58": "سرمایه", "59": "سینا",
    "60": "قرض‌الحسنه مهر", "61": "شهر", "62": "آینده", "63": "انصار", "64": "گردشگری",
    "65": "حکمت ایرانیان", "66": "دی", "69": "ایران زمین", "70": "قرض‌الحسنه رسالت",
    "75": "موسسه اعتباری ملل", "79": "مهر اقتصاد", "80": "خاورمیانه",
}


def bank_from_sheba(sheba: str) -> str | None:
    """Bank name from digits 4–5 of the sheba (after removing IR); unknown code → None."""
    digits = sheba[2:] if sheba[:2].upper() == "IR" else sheba
    return BANK_CODES.get(digits[3:5])


def format_sheba(sheba: str) -> str:
    """Display form for voucher descriptions (Rahkaran's own convention): IR + first 2 digits, then
    dash-separated groups of 4, ending with the final 2 — IR12-3456-7890-1234-5678-9012-34."""
    digits = sheba[2:]
    return "IR" + digits[:2] + "-" + "-".join(digits[i:i + 4] for i in range(2, len(digits), 4))


def normalize_sheba(text: str) -> str | None:
    """Cleanup + strict `IR` + 24 digits validation for manually edited shebas; None = invalid."""
    cleaned = _SHEBA_JUNK_RE.sub("", str(text).translate(_PERSIAN_DIGITS).upper())
    return cleaned if _SHEBA_RE.fullmatch(cleaned) else None


def extract_sheba_regex(texts: list[str]) -> str | None:
    """Definite pass: cleanup (Persian digits, spaces/dashes/ZWNJ) then `IR` + 24 digits."""
    for text in texts:
        cleaned = _SHEBA_JUNK_RE.sub("", str(text).translate(_PERSIAN_DIGITS))
        match = _SHEBA_RE.search(cleaned)
        if match:
            return match.group().upper()
    return None


async def extract_sheba_llm(texts: list[str]) -> str | None:
    """Fuzzy pass: the model only pulls out an existing string; the regex re-validates it (else None)."""
    sample = "\n".join(t[:300] for t in texts[:8])
    messages = [
        {"role": "system", "content": SHEBA_EXTRACT_SYSTEM},
        {"role": "user", "content": sample},
    ]
    result = await _complete_capped(messages)
    answer = (result.get("content") or "").strip()
    cleaned = _SHEBA_JUNK_RE.sub("", answer.translate(_PERSIAN_DIGITS))
    match = _SHEBA_RE.search(cleaned)
    return match.group().upper() if match else None


async def _complete_capped(messages: list[dict]) -> dict:
    """One assist call with a wall-clock cap (`DP_LLM_TIMEOUT_SECONDS`): a stalled provider is treated as
    "no answer" instead of blocking the job — the row just stays for the user."""
    timeout = get_settings().dp_llm_timeout_seconds
    try:
        return await asyncio.wait_for(get_match_llm_provider().complete(messages), timeout=timeout)
    except asyncio.TimeoutError:
        return {"content": "", "tool_calls": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0}}
