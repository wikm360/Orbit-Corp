"""Cause board (تابلوی علل تأخیر و توقف، فاز ۱): fixed categories classified by a deterministic keyword lexicon
over the managers' own notes (`vr_reports.narratives[*].raw_text`) and any note text already parsed.

No model in the loop — accuracy is measurable and the category is always shown beside the text so a human can
overrule it later. Unknown/blank texts classify as «دیگر». The lexicon lives here so the phase-2 alert rules and
the dashboard read the same categories."""

from collections import Counter

CAUSE_CATEGORIES = ("تأمین منابع", "کارفرما و معارض", "نگهداری و خرابی", "نقدینگی", "نیروی انسانی", "دیگر")
OTHER = "دیگر"

# Matched on normalize_text() output (ی/ک unified, ZWNJ stripped, digits folded) — spell both sides accordingly.
_LEXICON: dict[str, tuple[str, ...]] = {
    "تأمین منابع": ("تامین", "لوله", "شیرالات", "شیرآلات", "مصالح", "مواد", "قیر", "سیمان", "خرید", "تحویل", "نبود مواد", "انبار"),
    "کارفرما و معارض": ("کارفرما", "معارض", "ابلاغ", "دستور کار", "تاسیات", "خط لوله", "زمین", "دسترسی", "شهرداری", "اداره"),
    "نگهداری و خرابی": ("خرابی", "تعمیر", "نگهداری", "سرویس", "شکست", "دفرمه", "ایست", "از کار"),
    "نقدینگی": ("نقدینگی", "بودجه", "پرداخت", "وجه", "صورت وضعیت", "تسویه", "کسری"),
    "نیروی انسانی": ("نیرو", "پرسنل", "کارگر", "راننده", "اپراتور", "استخدام", "ترک کار", "غیبت"),
}


def classify_cause(text: object) -> str:
    """The first category whose keyword appears in the normalized text (lexicon order = priority); «دیگر» when
    nothing matches or the text is empty."""
    from app.features.volume_report.extraction.normalize import normalize_text

    normalized = normalize_text(str(text) if text is not None else "")
    if not normalized:
        return OTHER
    for category, keywords in _LEXICON.items():
        if any(keyword in normalized for keyword in keywords):
            return category
    return OTHER


def cause_board(notes: list[dict]) -> dict:
    """Aggregates classified notes: {categories: {name: count}, total, pareto} — pareto ordered by count desc.
    Each note keeps its `category` beside its text so a human can spot a mis-classification at a glance."""
    classified = [{**note, "category": classify_cause(note.get("text"))} for note in notes if note.get("text")]
    counts = Counter(item["category"] for item in classified)
    pareto = [{"category": category, "count": counts[category]} for category in sorted(counts, key=counts.get, reverse=True)]
    return {
        "total": len(classified),
        "categories": {category: counts.get(category, 0) for category in CAUSE_CATEGORIES},
        "pareto": pareto,
        "notes": classified,
    }
