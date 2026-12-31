"""Minimal Jalali↔Gregorian helpers for parsing shamsi date strings of imports.

Same 33-year leap rule as `volume_report.jalali` (kept local so this feature does
not depend on another feature's module). Only years 1300–1500 are covered, which
is the whole realistic range of contract/statement dates.
"""

from datetime import date, datetime, timedelta

_ANCHOR_YEAR, _ANCHOR_DATE = 1405, date(2026, 3, 21)  # 1405/01/01


def is_leap(jy: int) -> bool:
    return (25 * jy + 11) % 33 < 8  # Esfand has 30 days


def month_length(jy: int, month: int) -> int:
    if month <= 6:
        return 31
    if month <= 11:
        return 30
    return 30 if is_leap(jy) else 29


def _new_year(jy: int) -> date:
    """Gregorian date of 1 Farvardin of `jy`."""
    current, day = _ANCHOR_YEAR, _ANCHOR_DATE
    while current < jy:
        day += timedelta(days=366 if is_leap(current) else 365)
        current += 1
    while current > jy:
        current -= 1
        day -= timedelta(days=366 if is_leap(current) else 365)
    return day


def to_gregorian(jy: int, month: int, day: int) -> date:
    offset = sum(month_length(jy, m) for m in range(1, month)) + day - 1
    return _new_year(jy) + timedelta(days=offset)


def to_jalali(value: date) -> tuple[int, int, int]:
    jy = _ANCHOR_YEAR + (value - _ANCHOR_DATE).days // 366
    while _new_year(jy + 1) <= value:
        jy += 1
    while _new_year(jy) > value:
        jy -= 1
    days = (value - _new_year(jy)).days
    for month in range(1, 13):
        length = month_length(jy, month)
        if days < length:
            return jy, month, days + 1
        days -= length
    raise ValueError("unreachable")


def parse_jalali_date(text: str) -> date | None:
    """`1404/04/31` (or `-`/`.` separators, 1- or 2-digit parts) → Gregorian date; None if not a valid date."""
    parts = str(text or "").strip().replace("-", "/").replace(".", "/").split("/")
    if len(parts) != 3:
        return None
    try:
        jy, jm, jd = (int(p) for p in parts)
    except ValueError:
        return None
    if not (1300 <= jy <= 1500 and 1 <= jm <= 12 and 1 <= jd <= month_length(jy, jm)):
        return None
    return to_gregorian(jy, jm, jd)


def jalali_datetime(value: datetime) -> str:
    """Gregorian datetime → `YYYY/MM/DD` shamsi string (storage format of all module dates)."""
    jy, jm, jd = to_jalali(value.date())
    return f"{jy:04d}/{jm:02d}/{jd:02d}"
