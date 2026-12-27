"""Plain keyword classification of machines and contractor rows. Deliberately rule-based and editable: the lab shows
the category next to the source text, and a wrong one is a one-line fix here (manual overrides come in phase 2)."""

import re

from app.features.data_lab.extraction.model import label

# Order matters: the first hit wins ("تانکر سوخت" is a tanker, not fuel; "تراکتور" is not a "تراک").
_FAMILIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("bulldozer", ("بلدوزر", "بولدوزر", "بلدزر", "دوزر")),
    ("loader", ("لودر", "مینی لودر")),
    ("grader", ("گریدر",)),
    ("roller", ("غلطک", "غلتک", "کمپکتور")),
    ("excavator", ("بیل", "پیکور")),
    ("crane", ("جرثقیل", "بالابر", "تلسکوپی", "لیفتراک")),
    ("mixer", ("میکسر",)),
    ("tanker", ("تانکر", "آبپاش", "سوخت")),
    ("lowbed", ("کمرشکن", "تریلی", "کشنده", "تریلر")),
    ("truck", ("کمپرسی", "کامیون", "کامیونت", "دامپتراک", "خاور", "بی بن", "ایسوزو", "امیکو", "آمیکو", "ده چرخ", "ولوو", "بنز", "fm")),
    ("generator", ("ژنراتور", "موتور برق", "موتوربرق", "دیزل ژنراتور")),
    ("compressor", ("کمپرسور",)),
    ("paver", ("فینیشر", "فنیشر", "اسفالت تراش")),
    ("pump", ("پمپ",)),
    ("drill", ("دریل", "حفار", "واگن")),
    ("tractor", ("تراکتور",)),
    ("plant", ("سنگ شکن", "بچینگ", "کارخانه")),
    ("vehicle", ("وانت", "سواری", "پژو", "پراید", "سمند", "تویوتا", "مزدا", "نیسان", "امبولانس", "آمبولانس", "کارا", "کی ام سی", "راو-", "تیبا", "دنا", "کاپرا", "ریچ", "kmc", "مینی بوس", "اتوبوس", "پیکاپ", "ون", "خودرو", "ماشین")),
)
_L_BIL = label("بیل")
_FAMILY_WORDS = tuple((family, tuple(label(w) for w in words)) for family, words in _FAMILIES)
FAMILY_TITLES = {
    "bulldozer": "بلدوزر", "loader": "لودر", "grader": "گریدر", "roller": "غلطک", "excavator": "بیل مکانیکی",
    "crane": "جرثقیل", "mixer": "میکسر", "tanker": "تانکر", "lowbed": "کمرشکن/تریلی", "truck": "کمپرسی/کامیون",
    "generator": "ژنراتور", "compressor": "کمپرسور", "paver": "فینیشر/تراش", "pump": "پمپ", "drill": "دریل/حفاری",
    "tractor": "تراکتور", "plant": "کارخانه/سنگ‌شکن", "vehicle": "خودرو سبک", "other": "سایر",
}


def machine_family(name: str) -> str:
    words = label(name)
    padded = f" {words} "
    for family, keys in _FAMILY_WORDS:
        for key in keys:
            # Very short words must be whole words ("ون" is inside many words, and so is "بیل").
            if (f" {key} " in padded) if len(key) <= 2 or key == _L_BIL else (key in words):
                return family
    return "other"


_COUNT_WORDS = {"یک": 1, "یکدستگاه": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10}
_COUNT_RE = re.compile(r"(\d+|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده)\s*دستگاه")


def machine_count(description: str) -> int | None:
    match = _COUNT_RE.search(label(description))
    if not match:
        return None
    raw = match.group(1)
    return int(raw) if raw.isdigit() else _COUNT_WORDS[raw]


def _any(words: str, *keys: str) -> bool:
    return any(label(k) in words for k in keys)


def contractor_category(description: str) -> str:
    """work (a contractor doing a job) | rental (equipment) | transport | purchase | services (cars, housing, staff
    support, consultants…) | unknown (often just a person's name)."""
    words = label(description)
    if not words:
        return "unknown"
    family = machine_family(words)
    if _any(words, "منزل", "خانه", "مشاور", "نظارت", "چاه آب", "قنات", "نگهبان", "رستوران", "غذا", "اینترنت", "تلفن", "نقشه بردار", "اشپز", "آشپز", "امبولانس", "آمبولانس", "کارا", "کی ام سی", "راو-", "ازمایشگاه", "آزمایشگاه"):
        return "services"
    if _any(words, "حمل", "کرایه", "باربری"):
        return "transport"
    if words.startswith(label("خرید")):
        return "purchase"
    rented = _any(words, "اجاره", "استیجار", "اجااره")
    if family == "vehicle" and not _any(words, "پیمانکار"):
        return "services"
    if rented and family != "other":
        return "rental"
    if _any(words, "پیمانکار", "اکیپ", "اجرا", "ابنیه", "خاکبرداری", "آسفالت", "بتن", "آرماتور", "قالب", "ساخت", "نصب", "حفاری", "لوله"):
        return "work"
    if rented:
        return "rental"
    if family != "other" and family != "vehicle":
        return "rental"
    return "unknown"


CATEGORY_TITLES = {"work": "پیمانکار کار", "rental": "اجاره‌ی دستگاه", "transport": "حمل", "purchase": "خرید", "services": "خدمات", "unknown": "نامشخص"}
