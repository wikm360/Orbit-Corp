"""Project-name → level-5 code resolution (pure functions, no DB/IO).

Ladder (the job layer in `service.py` drives it and owns persistence/logging):
  0. exact `norm_key` lookup in `dp_project_codes`                     — done by the caller (dict.get)
  1. `fuzzy_mapping_match`: fuzzy against the REGISTERED names         — no SQL
  2. `search_centers`: tiered search over the Rahkaran 66xxxx centers — one cached SELECT per run
     (+ `apply_activity` to break ties between identically-titled centers)

Design notes (validated against the real 66xxxx centers, see `.agents/flows/daily-payments.md`):
- More than one candidate is never silently picked, EXCEPT identical titles broken by recent voucher activity
  (e.g. «دفتر مرکزی» = 661070 vs the near-dead duplicate 661254). Activity must NOT break ties between
  different titles: an owner name like «گهر زمین» appears inside many unrelated projects' titles.
- Token-level matching only (never raw substring): «راور» must not match inside «فرآورش».
- Numeric tokens must be equal («معدن 4» ≠ «معدن 3») and names under 4 letters are never fuzzy-matched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.core.text_normalization import norm_key

FUZZY_MAPPING_THRESHOLD = 0.85  # below this «معدن 4»→«معدن 3»-style coincidences start to pass (tested at 0.80)
TOKEN_SUBSET_SCORE = 0.9  # registered «زرند» vs file «زرند سیریز» (one name's tokens ⊆ the other's)
MIN_FUZZY_LENGTH = 4  # compact letters; «زرن»/«چنگ» never fuzzy-match «زرند»/«چنگوله»
PARTIAL_COVERAGE = 0.5  # tier 4: share of the name's rare tokens present in the title (suggestion only)
ACTIVITY_DOMINANCE = 10  # winner needs ≥ 10× the runner-up's last-12-month vouchers …
ACTIVITY_MIN = 20  # … and at least this many
MAX_CANDIDATES = 5

# Tier numbers (smaller = stronger). 1–3 resolve automatically when unique; 4 is only ever a suggestion.
TIER_EXACT, TIER_CONTIGUOUS, TIER_ALL_TOKENS, TIER_PARTIAL = 1, 2, 3, 4

_STOP_TOKENS = frozenset("پروژه احداث عملیات قرارداد ق و در به از شرکت".split())
_CHAR_FIXES = str.maketrans({"ى": "ی", "ھ": "ه", "آ": "ا", "أ": "ا", "إ": "ا", "ؤ": "و", "ئ": "ی", "ة": "ه", "ـ": ""})
_DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670]")


@dataclass(frozen=True)
class ProjectCandidate:
    code: str
    title: str
    tier: int = 0
    score: float = 0.0
    activity: int | None = None

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "title": self.title}
        if self.tier:
            data["tier"] = self.tier
        if self.score:
            data["score"] = round(self.score, 2)
        if self.activity is not None:
            data["activity"] = self.activity
        return data


@dataclass
class ProjectMatch:
    # exact-normalized/fuzzy: resolved against the registered mapping · found: unique 66xxxx center ·
    # suggested: single weak candidate (needs a human) · ambiguous: several candidates · none
    status: str = "none"
    code: str | None = None
    title: str | None = None
    reason: str = ""
    score: float = 1.0
    candidates: list[ProjectCandidate] = field(default_factory=list)
    needs_activity: bool = False  # identical-title duplicates: the caller may break the tie with voucher activity

    @property
    def resolved(self) -> bool:
        return self.status in ("fuzzy", "found") and self.code is not None


def project_key(text: str) -> str:
    """`norm_key` plus the Arabic/Urdu letter variants and diacritics that real files carry (ى ھ آ أ ئ ـ …)."""
    key = norm_key(text).translate(_CHAR_FIXES)
    return " ".join(_DIACRITICS_RE.sub("", key).split())


def _compact(text: str) -> str:
    return text.replace(" ", "")


def _numbers(tokens: list[str]) -> frozenset[str]:
    return frozenset(t for t in tokens if t.isdigit())


# ------------------------------------------------------------------ rung 1: registered names

def fuzzy_mapping_match(name: str, mapping: dict[str, str]) -> ProjectMatch:
    """Fuzzy lookup of a file project name against the registered names (`mapping`: norm name → code).
    Candidates that agree on ONE code resolve (two registered spellings of one project are no ambiguity);
    different codes → ambiguous."""
    key = project_key(name)
    tokens = key.split()
    compact = _compact(key)
    if not compact:
        return ProjectMatch()
    nums = _numbers(tokens)
    scored: list[tuple[float, str, str]] = []
    for registered, code in mapping.items():
        reg_key = project_key(registered)
        reg_tokens = reg_key.split()
        reg_compact = _compact(reg_key)
        if not reg_compact:
            continue
        if reg_compact == compact:
            scored.append((1.0, code, registered))
            continue
        if nums != _numbers(reg_tokens) or min(len(compact), len(reg_compact)) < MIN_FUZZY_LENGTH:
            continue
        score = SequenceMatcher(None, compact, reg_compact).ratio()
        a, b = set(tokens), set(reg_tokens)
        if a <= b or b <= a:  # one name is the other plus extra words
            score = max(score, TOKEN_SUBSET_SCORE)
        if score >= FUZZY_MAPPING_THRESHOLD:
            scored.append((score, code, registered))
    if not scored:
        return ProjectMatch()
    scored.sort(key=lambda item: -item[0])
    candidates = [ProjectCandidate(code, registered, score=score) for score, code, registered in scored]
    if len({c.code for c in candidates}) == 1:
        best = candidates[0]
        return ProjectMatch(
            status="fuzzy", code=best.code, title=best.title, score=best.score,
            reason="normalized" if best.score >= 1.0 else f"ratio {best.score:.2f}", candidates=candidates[:MAX_CANDIDATES],
        )
    unique = list({c.code: c for c in reversed(candidates)}.values())  # best-scoring registered name per code
    unique.sort(key=lambda c: -c.score)
    return ProjectMatch(status="ambiguous", reason="registered", candidates=unique[:MAX_CANDIDATES])


# ------------------------------------------------------------------ rung 2: Rahkaran 66xxxx centers

def _contiguous(name_tokens: list[str], title_tokens: list[str]) -> bool:
    """The name is a contiguous run of title tokens, tolerating glued/split spellings
    («گهرزمین» ⇄ «گهر زمین»). Token boundaries only — never a substring inside a word."""
    target = "".join(name_tokens)
    for start in range(len(title_tokens)):
        built = ""
        for token in title_tokens[start:]:
            built += token
            if built == target:
                return True
            if not target.startswith(built):
                break
    return False


def _tier(name_tokens: list[str], title: str) -> int | None:
    title_tokens = project_key(title).split()
    if not title_tokens:
        return None
    nums = _numbers(name_tokens)
    if nums and not nums <= set(title_tokens):
        return None
    if "".join(title_tokens) == "".join(name_tokens):
        return TIER_EXACT
    if _contiguous(name_tokens, title_tokens):
        return TIER_CONTIGUOUS
    present = set(title_tokens)
    if all(t in present for t in name_tokens):
        return TIER_ALL_TOKENS
    rare = [t for t in name_tokens if len(t) >= 3 and t not in _STOP_TOKENS and not t.isdigit()]
    if len(rare) >= 2 and sum(t in present for t in rare) / len(rare) >= PARTIAL_COVERAGE:
        return TIER_PARTIAL
    return None


def search_centers(name: str, centers: list) -> ProjectMatch:
    """Tiered search over active 66xxxx centers (`centers`: objects with `.dl_code` / `.dl_title`).
    The strongest tier that has any candidate decides; a unique candidate resolves (tiers 1–3) or is merely
    suggested (tier 4); several → ambiguous."""
    name_tokens = project_key(name).split()
    if not name_tokens:
        return ProjectMatch()
    hits: list[ProjectCandidate] = []
    for center in centers:
        tier = _tier(name_tokens, center.dl_title)
        if tier is not None:
            hits.append(ProjectCandidate(str(center.dl_code), center.dl_title, tier=tier))
    if not hits:
        return ProjectMatch()
    best = min(c.tier for c in hits)
    pool = [c for c in hits if c.tier == best]
    if len(pool) == 1:
        only = pool[0]
        return ProjectMatch(
            status="suggested" if best == TIER_PARTIAL else "found",
            code=only.code, title=only.title, reason=f"tier {best}", candidates=pool,
        )
    return ProjectMatch(
        status="ambiguous", reason=f"tier {best}", candidates=pool[:MAX_CANDIDATES],
        needs_activity=best == TIER_EXACT,
    )


def apply_activity(match: ProjectMatch, activity: dict[str, int]) -> ProjectMatch:
    """Break an identical-title tie by last-12-month voucher counts (dominance + minimum volume required)."""
    ranked = sorted(
        (ProjectCandidate(c.code, c.title, tier=c.tier, activity=activity.get(c.code, 0)) for c in match.candidates),
        key=lambda c: -(c.activity or 0),
    )
    top = ranked[0]
    runner_up = ranked[1].activity or 0 if len(ranked) > 1 else 0
    if (top.activity or 0) >= ACTIVITY_MIN and (top.activity or 0) >= ACTIVITY_DOMINANCE * max(runner_up, 1):
        return ProjectMatch(
            status="found", code=top.code, title=top.title,
            reason=f"tier 1 + activity {top.activity} vs {runner_up}", candidates=ranked,
        )
    return ProjectMatch(status="ambiguous", reason=match.reason, candidates=ranked)
