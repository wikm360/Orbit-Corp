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
"""

import asyncio
import re
from dataclasses import dataclass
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
# the opening voucher, so this IS the current balance the accountant reasons about (R7).
SQL_PERSON_BALANCES = """
SELECT sl_code, total_debit, total_credit, balance_net_debit
FROM ai.counterparty_balances
WHERE counterparty_dl_code = %s AND sl_code IN ({placeholders})
"""
# ai.ledger_lines: last payment-related lines of the person; is_valid_for_reports=1 includes temporary
# vouchers on purpose (R10: «موقت یا قطعی هر دو مجاز»), newest first.
SQL_PERSON_RECENT_LINES = """
SELECT TOP {top} jalali_date, voucher_number, voucher_state, line_description, voucher_description
FROM ai.ledger_lines
WHERE counterparty_dl_code = %s AND is_valid_for_reports = 1
ORDER BY voucher_date DESC, voucher_sequence DESC, line_id DESC
"""

FUZZY_RATIO_THRESHOLD = 0.9
FUZZY_EDIT_THRESHOLD = 2
# dl_accounts (persons + companies) is fetched whole for the matching ladder; the real company has 7k+ rows.
_MAX_DL_ACCOUNTS = 20000
_SHEBA_RE = re.compile(r"IR\d{24}", re.IGNORECASE)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SHEBA_JUNK_RE = re.compile(r"[\s\u200c\-_.]")

PERSON_MATCH_SYSTEM = (
    "تو یک دستیار تطبیق نام در سیستم حسابداری هستی. ورودی یک نام ردیف پرداخت و چند نامزد از دیتابیس است. "
    "فقط اگر یک نامزد قطعاً همان شخص/شرکت است، عیناً عنوان دقیق همان نامزد را برگردان. "
    "در صورت تردید یا عدم تطابق فقط کلمه NOTHING را بنویس. هیچ کد یا مبلغی تولید نکن."
)
SHEBA_EXTRACT_SYSTEM = (
    "از متن شرح سندهای حسابداری، شماره شبا (۲۶ کاراکتر، شروع با IR) را استخراج کن. "
    "فقط خود رشته شبا را بدون هیچ متن اضافه‌ای بنویس؛ اگر شبا وجود ندارد فقط NOTHING را بنویس."
)


@dataclass
class DlCandidate:
    dl_code: str
    dl_title: str
    dl_category: str | None = None

    @property
    def title_norm(self) -> str:
        return norm_key(self.dl_title)


@dataclass
class MatchOutcome:
    level4_code: str | None = None
    matched_name: str | None = None
    source: str = "unmatched"  # alias | exact | fuzzy | unmatched
    fuzzy: bool = False
    suggestion: tuple[str, str] | None = None  # (dl_code, title) proposed by the LLM — never auto-applied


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


class RahkaranReader:
    """Per-run facade with an in-run cache: several rows of the same person = one query each (R7)."""

    def __init__(self) -> None:
        self._candidates: list[DlCandidate] | None = None
        self._balances: dict[str, dict[str, MoeinBalance]] = {}
        self._descriptions: dict[str, list[str]] = {}

    async def candidates(self) -> list[DlCandidate]:
        if self._candidates is None:
            # This company has 7k+ persons/companies: the cap must exceed the whole table, never silently truncate it.
            rows = await _query(SQL_PERSON_DL_ACCOUNTS, max_rows=_MAX_DL_ACCOUNTS)
            self._candidates = [
                DlCandidate(str(r["dl_code"]).strip(), str(r["dl_title"]).strip(),
                            str(r["dl_category"]).strip() if r.get("dl_category") else None)
                for r in rows
            ]
        return self._candidates

    async def balances(self, dl_code: str, target_codes: list[str]) -> dict[str, MoeinBalance]:
        if dl_code not in self._balances:
            placeholders = ", ".join(["%s"] * len(target_codes))
            # Bind every placeholder: the party code first, then the target moein list.
            rows = await _query(
                SQL_PERSON_BALANCES.format(placeholders=placeholders),
                (dl_code, *target_codes),
                len(target_codes),
            )
            self._balances[dl_code] = {
                str(r["sl_code"]).strip(): MoeinBalance(
                    str(r["sl_code"]).strip(),
                    Decimal(str(r["total_debit"] or 0)),
                    Decimal(str(r["total_credit"] or 0)),
                    Decimal(str(r["balance_net_debit"] or 0)),
                )
                for r in rows
            }
        return self._balances[dl_code]

    async def recent_descriptions(self, dl_code: str, limit: int = 10) -> list[str]:
        """Last line/voucher descriptions of the person for sheba extraction (R10)."""
        if dl_code not in self._descriptions:
            rows = await _query(SQL_PERSON_RECENT_LINES.format(top=int(limit)), (dl_code,), limit)
            texts: list[str] = []
            for r in rows:
                for column in ("line_description", "voucher_description"):
                    value = (r.get(column) or "").strip()
                    if value:
                        texts.append(value)
            self._descriptions[dl_code] = texts
        return self._descriptions[dl_code]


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


def fuzzy_match(name_norm: str, candidate_title_norm: str) -> bool:
    """Word-level similarity ≥ 0.9 (token-sorted ratio) or edit distance ≤ 2 on the compact strings."""
    if not name_norm or not candidate_title_norm:
        return False
    if SequenceMatcher(None, _token_sorted(name_norm), _token_sorted(candidate_title_norm)).ratio() >= FUZZY_RATIO_THRESHOLD:
        return True
    return edit_distance(name_norm.replace(" ", ""), candidate_title_norm.replace(" ", "")) <= FUZZY_EDIT_THRESHOLD


def match_person(name_raw: str, name_norm: str, candidates: list[DlCandidate], aliases: dict[str, DlCandidate]) -> MatchOutcome:
    """Ladder rungs 1–3 (deterministic). The LLM rung lives in `llm_suggest_person` — a proposal only."""
    name_norm = norm_key(name_norm)  # defensive: callers store normalized names already
    by_code: dict[str, DlCandidate] = {}
    for candidate in candidates:
        by_code.setdefault(candidate.dl_code, candidate)

    alias_hit = aliases.get(name_norm)
    if alias_hit:  # rung 1: a previously confirmed alias — automatic
        return MatchOutcome(alias_hit.dl_code, alias_hit.dl_title, source="alias")

    exact = [c for c in by_code.values() if c.title_norm == name_norm]
    if len(exact) == 1:  # rung 2
        return MatchOutcome(exact[0].dl_code, exact[0].dl_title, source="exact")

    fuzzy = [c for c in by_code.values() if c.title_norm != name_norm and fuzzy_match(name_norm, c.title_norm)]
    if len(exact) > 1 or len(fuzzy) > 1:
        # Confirmed principle (party_duplicates): no automatic multi-candidate or chained matching.
        return MatchOutcome(suggestion=None)
    if len(fuzzy) == 1:  # rung 3: single candidate, hard threshold, flagged
        return MatchOutcome(fuzzy[0].dl_code, fuzzy[0].dl_title, source="fuzzy", fuzzy=True)
    return MatchOutcome()


async def llm_suggest_person(name_raw: str, name_norm: str, candidates: list[DlCandidate]) -> tuple[str, str] | None:
    """Rung 4: proposal only. The answer must equal exactly one candidate title (normalized) — else None."""
    from app.providers.llm_provider import get_llm_provider

    if not candidates:
        return None
    listing = "\n".join(f"- {c.dl_title} ({c.dl_code})" for c in candidates[:15])
    messages = [
        {"role": "system", "content": PERSON_MATCH_SYSTEM},
        {"role": "user", "content": f"نام ردیف: {name_raw}\n\nنامزدها:\n{listing}\n\nپاسخ:"},
    ]
    result = await get_llm_provider().complete(messages)
    answer = (result.get("content") or "").strip().strip("`\"'")
    if not answer or "nothing" in answer.lower():
        return None
    answer_norm = norm_key(answer)
    for candidate in candidates[:15]:
        if candidate.title_norm == answer_norm:
            return candidate.dl_code, candidate.dl_title
    return None


def fuzzy_candidates(name_norm: str, candidates: list[DlCandidate], limit: int = 15) -> list[DlCandidate]:
    """Ranked short-list handed to the LLM for unmatched/ambiguous names (closest first)."""
    def score(candidate: DlCandidate) -> float:
        return SequenceMatcher(None, _token_sorted(name_norm), _token_sorted(candidate.title_norm)).ratio()

    ranked = sorted(candidates, key=score, reverse=True)
    return ranked[:limit]


# ------------------------------------------------------------------ sheba extraction (R10)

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
    from app.providers.llm_provider import get_llm_provider

    sample = "\n".join(t[:300] for t in texts[:8])
    messages = [
        {"role": "system", "content": SHEBA_EXTRACT_SYSTEM},
        {"role": "user", "content": sample},
    ]
    result = await get_llm_provider().complete(messages)
    answer = (result.get("content") or "").strip()
    cleaned = _SHEBA_JUNK_RE.sub("", answer.translate(_PERSIAN_DIGITS))
    match = _SHEBA_RE.search(cleaned)
    return match.group().upper() if match else None
