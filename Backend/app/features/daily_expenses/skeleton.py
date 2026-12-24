"""Deterministic fuzzy search over Rahkaran persons/projects, built for SPOKEN names (pure, no I/O).

Speech-to-text damages names in ways spelling-based fuzzy matching can't see: spaces inserted or lost («ضیا الدینی»,
«ک ری می شا هابی»), long vowels / hamza dropped or added («ضیاءالدین» ↔ «ضیاءالدینی»), a joint account's middle words skipped.
Two tools:
  * `chain_match` — the query's CONSONANT skeleton must be exactly covered by an ordered subsequence of the title's word
    skeletons (so a name that skips middle words still matches, and STT fragments collapse onto the real spelling);
  * `search` — scored candidate list (whole-word hit > skeleton-word hit > partial) used by the agent's search tools.
Measured on the real 7 149-account chart: the 3 test names (two-person petty-cash accounts) were each found uniquely.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.core.text_normalization import norm_key

_VOWELISH = re.compile(r"[اآأإیيئؤءوه]")
MIN_CHAIN_LEN = 5  # shorter skeletons match far too many accounts to mean anything


def skel(word: str) -> str:
    return _VOWELISH.sub("", norm_key(word))


def _words(text: str) -> list[str]:
    return norm_key(text).split()


def chain_match(query: str, title: str) -> bool:
    q = "".join(skel(w) for w in _words(query))
    if len(q) < MIN_CHAIN_LEN:
        return False
    skeletons = [skel(w) for w in _words(title)]

    def go(pos: int, start: int) -> bool:
        if pos == len(q):
            return True
        for j in range(start, len(skeletons)):
            w = skeletons[j]
            if len(w) >= 2 and q.startswith(w, pos) and go(pos + len(w), j + 1):
                return True
        return False

    return go(0, 0)


@dataclass
class Hit:
    code: str
    title: str
    score: int


def _compact(text: str) -> str:
    return "".join(_words(text))


def score_title(query: str, title: str, fuzzy: bool = False) -> int:
    """0 = unrelated. Whole-word hit 3 (≥4 letters; 1 for short words) · same skeleton 2 · partial skeleton 1 · chain +4.
    `fuzzy` adds whole-name similarity (projects have short titles whose spoken form is mangled as a whole: «زرنسریز» ≈ «زرند-سیریز»)."""
    q_words = [w for w in _words(query) if len(w) >= 2]
    t_words = _words(title)
    t_skel = [skel(w) for w in t_words]
    total = 0
    for w in q_words:
        k = skel(w)
        if w in t_words:
            total += 3 if len(w) >= 4 else 1
        elif len(k) >= 3 and k in t_skel:
            total += 2
        elif len(k) >= 4 and any(len(t) >= 3 and (k in t or t in k) for t in t_skel):
            total += 1
    if chain_match(query, title):
        total += 4
    if fuzzy:
        # Real project titles are long descriptors («(پیمان …) احداث … زرند-سیریز»): compare the mangled name with every
        # word and every adjacent word pair, not only with the whole title.
        q = _compact(query)
        spans = [t_words[i] for i in range(len(t_words))] + [t_words[i] + t_words[i + 1] for i in range(len(t_words) - 1)]
        ratio = max([SequenceMatcher(None, q, _compact(title)).ratio()] + [SequenceMatcher(None, q, w).ratio() for w in spans if len(w) >= 3])
        total += 4 if ratio >= 0.8 else (2 if ratio >= 0.65 else 0)
    return total


def search(query: str, items: list[tuple[str, str]], prefer: set[str] | None = None, limit: int = 10, min_score: int = 3,
           fuzzy: bool = False) -> list[Hit]:
    """`items` = (code, title). Best first; codes in `prefer` (e.g. petty-cash holders) win ties."""
    prefer = prefer or set()
    hits = [Hit(code, title, sc) for code, title in items if (sc := score_title(query, title, fuzzy)) >= min_score]
    hits.sort(key=lambda h: (-h.score, h.code not in prefer, h.title))
    return hits[:limit]
