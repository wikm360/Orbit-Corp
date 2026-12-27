"""Which company and which period a file is about, read from its name and title lines. Pure (no DB)."""

import re
from collections import Counter
from datetime import date

from app.features.data_lab.extraction.model import SheetGrid, label
from app.features.volume_report.extraction.period_range import PeriodRange, find_period_range, resolve_period
from app.features.volume_report.jalali import MONTHS

_TITLE_ROWS = 4
# «25 الی 01 آذر»: the first day belongs to the month before the one named.
_CROSSING = re.compile(r"(\d{1,2})\s*(?:الی|تا|-|–)\s*(\d{1,2})\s*(" + "|".join(MONTHS) + r")(?:\s*ماه)?(?:\s*(1[34]\d\d))?")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_MIN_DAYS, _MAX_DAYS = 3, 35
_WEAK_WORDS = {"شرکت", "نصر", "عمران", "سازه", "گستر", "سهامی", "خاص"}


def titles(grids: list[SheetGrid]) -> list[str]:
    """Text of the first rows of every visible sheet."""
    out = []
    for grid in grids:
        if grid.is_hidden:
            continue
        for row in grid.rows[:_TITLE_ROWS]:
            out.extend(cell for cell in row if isinstance(cell, str) and len(cell) > 4)
    return out


def _squash(value: str) -> str:
    return label(value).replace(" ", "")


def match_company(candidates: list[tuple[str, list[str]]], filename: str, grids: list[SheetGrid]) -> str | None:
    """`candidates` = (name, aliases). The file name is checked first, then titles that mention «شرکت», then all titles.
    Returns the matching candidate's name."""
    if not candidates:
        return None
    heads = titles(grids)
    haystacks = [_squash(filename), " ".join(_squash(t) for t in heads if "شرکت" in t), " ".join(_squash(t) for t in heads)]
    keys: list[tuple[str, str]] = []
    for name, aliases in candidates:
        for text in (name, *aliases):
            bare = " ".join(w for w in label(text).split() if w != "شرکت")
            if not bare:
                continue
            keys.append((bare.replace(" ", ""), name))
            keys.extend((word, name) for word in bare.split() if len(word) >= 4 and word not in _WEAK_WORDS)
    keys.sort(key=lambda item: -len(item[0]))  # the most specific key wins
    for haystack in haystacks:
        for key, name in keys:
            if len(key) >= 3 and key in haystack:
                return name
    return None


def company_from_titles(grids: list[SheetGrid]) -> str | None:
    """A title line that IS a company name («شرکت آبادگران رفاه»); contractor names in table bodies are not looked at."""
    for text in titles(grids):
        words = label(text).split()
        if words and words[0] == "شرکت" and 2 <= len(words) <= 6:
            return " ".join(text.split())
    return None


def parse_period(text: str, reference: date) -> tuple[date, date] | None:
    text = text.translate(_DIGITS).replace("لغایت", "الی")
    found = find_period_range(text)
    short = _CROSSING.search(text)
    if short and int(short.group(1)) > 20 and int(short.group(2)) < 12 and (found is None or found.end_month is None):
        month = MONTHS.index(short.group(3)) + 1
        if month > 1:
            year = int(short.group(4)) if short.group(4) else None
            found = PeriodRange(year, month - 1, int(short.group(1)), int(short.group(2)), end_month=month)
    if found is None:
        return None
    resolved = resolve_period(found, reference)
    if resolved is None or not _MIN_DAYS <= (resolved[1] - resolved[0]).days + 1 <= _MAX_DAYS:
        return None  # a single date stamp, or a typo that spans months
    return resolved


def detect_period(filename: str, grids: list[SheetGrid], reference: date) -> tuple[date, date] | None:
    """The period most title lines agree on."""
    votes: Counter[tuple[date, date]] = Counter()
    for text in [filename, *titles(grids)]:
        resolved = parse_period(text, reference)
        if resolved is not None:
            votes[resolved] += 1
    return votes.most_common(1)[0][0] if votes else None
