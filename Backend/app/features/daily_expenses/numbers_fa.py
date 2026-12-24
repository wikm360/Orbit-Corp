"""Deterministic Persian number / date / document-number parsing from spoken words (STT output).

Why this exists: the model that cleans the transcript is never trusted with the FINAL number. It only returns
the words as spoken («یک میلیارد و پانصد و سی و چهار میلیون و پانصد هزار»); this pure module turns them into
digits, so a hallucinated digit can't reach a voucher. Pure functions, no I/O — fully unit-testable.

Covers: amounts (ریال default, تومان ×10), jalali dates spoken as words («بیست و یکم مهرماه هزار و چهارصد و پنج»)
and ناسین document numbers read digit-group by digit-group («هزار و چهارصد و پنج دو صفر چهل و هفت یازده» →
1405004711).
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

_DIGIT_TABLE = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_ZWNJ = "\u200c\u200d\u200f\u200e"

_UNITS = {
    "صفر": 0, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6, "هفت": 7, "هشت": 8, "نه": 9,
}
_TEENS = {
    "ده": 10, "یازده": 11, "دوازده": 12, "سیزده": 13, "چهارده": 14, "پانزده": 15, "شانزده": 16,
    "هفده": 17, "هجده": 18, "نوزده": 19,
}
_TENS = {"بیست": 20, "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60, "هفتاد": 70, "هشتاد": 80, "نود": 90}
_HUNDREDS = {
    "صد": 100, "یکصد": 100, "دویست": 200, "سیصد": 300, "چهارصد": 400, "پانصد": 500,
    "ششصد": 600, "هفتصد": 700, "هشتصد": 800, "نهصد": 900,
}
_SCALES = {"هزار": 10**3, "میلیون": 10**6, "میلیارد": 10**9, "بیلیون": 10**9, "تریلیون": 10**12}

# Colloquial / STT variants → canonical word.
_CANON = {
    "یه": "یک", "یکی": "یک", "چار": "چهار", "شیش": "شش", "پونصد": "پانصد", "پونصد.": "پانصد",
    "هشصد": "هشتصد", "هفصد": "هفتصد", "نُه": "نه", "سی‌": "سی", "پونزده": "پانزده", "شونزده": "شانزده",
    "دویس": "دویست", "سیصد.": "سیصد", "چهارصد.": "چهارصد", "هزارو": "هزار", "میلیونو": "میلیون",
    "ميليون": "میلیون", "ميليارد": "میلیارد", "ملیون": "میلیون", "ملیارد": "میلیارد", "میلیاردو": "میلیارد",
}
# «چهار صد» spoken apart → merged hundreds.
_SPLIT_HUNDREDS = {
    "یک": "صد", "دو": "دویست", "سه": "سیصد", "چهار": "چهارصد", "پنج": "پانصد",
    "شش": "ششصد", "هفت": "هفتصد", "هشت": "هشتصد", "نه": "نهصد",
}
_CURRENCY_WORDS = {"ریال", "ریالی", "تومان", "تومن", "تومانی", "مبلغ", "به", "حدود", "جمعا", "جمعاً", "تقریبا", "تقریباً", "مجموعا"}
_TOMAN_WORDS = {"تومان", "تومن", "تومانی"}

_ORDINALS = {
    "اول": 1, "یکم": 1, "دوم": 2, "سوم": 3, "چهارم": 4, "پنجم": 5, "ششم": 6, "هفتم": 7, "هشتم": 8, "نهم": 9,
    "دهم": 10, "یازدهم": 11, "دوازدهم": 12, "سیزدهم": 13, "چهاردهم": 14, "پانزدهم": 15, "شانزدهم": 16,
    "هفدهم": 17, "هجدهم": 18, "نوزدهم": 19, "بیستم": 20, "سیم": 30, "سی‌ام": 30, "سیام": 30, "سی‌ُم": 30,
}
_MONTHS = {
    "فروردین": 1, "اردیبهشت": 2, "خرداد": 3, "تیر": 4, "مرداد": 5, "شهریور": 6,
    "مهر": 7, "آبان": 8, "آذر": 9, "دی": 10, "بهمن": 11, "اسفند": 12,
}
_DATE_FILLER = {"مورخ", "مورخه", "به", "تاریخ", "در", "روز", "از", "ی", "ماه", "سال", "سند", "فاکتور", "و"}


def normalize_text(text: str | None) -> str:
    """Persian digits → ASCII, ZWNJ-ish marks → space, Arabic ي/ك → ی/ک, thousand separators removed, spaces collapsed."""
    value = (text or "").translate(_DIGIT_TABLE).replace("ي", "ی").replace("ك", "ک")
    for ch in _ZWNJ:
        value = value.replace(ch, " ")
    value = re.sub(r"(?<=\d)[,٬](?=\d{3})", "", value)  # 1,534,500,000 → 1534500000
    value = re.sub(r"[،,;؛:()\[\]{}«»\"'!؟?]", " ", value)
    value = value.replace("-", " ").replace("_", " ")
    return re.sub(r"\s+", " ", value).strip()


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for tok in normalize_text(text).split(" "):
        if not tok:
            continue
        tok = _CANON.get(tok, tok)
        # glued «و»: «ودو» is too ambiguous; only a leading «و» before a number word is peeled («وپانصد»).
        if tok.startswith("و") and len(tok) > 1 and _classify(tok[1:]) is not None:
            out.extend(["و", _CANON.get(tok[1:], tok[1:])])
            continue
        out.append(tok)
    merged: list[str] = []
    for tok in out:
        if tok == "صد" and merged and merged[-1] in _SPLIT_HUNDREDS:
            merged[-1] = _SPLIT_HUNDREDS[merged[-1]]
            continue
        merged.append(tok)
    return merged


def _classify(tok: str) -> str | None:
    """Z zero · U 1-9 · E 10-19 · T tens · H hundreds · S scale · D digit literal · A «و» · None unknown."""
    if tok in ("و",):
        return "A"
    if tok == "صفر":
        return "Z"
    if tok in _UNITS:
        return "U"
    if tok in _TEENS:
        return "E"
    if tok in _TENS:
        return "T"
    if tok in _HUNDREDS:
        return "H"
    if tok in _SCALES:
        return "S"
    if tok.isdigit():
        return "D"
    return None


def _value(tok: str) -> int:
    for table in (_UNITS, _TEENS, _TENS, _HUNDREDS, _SCALES):
        if tok in table:
            return table[tok]
    return int(tok)


# ----------------------------------------------------------------------------- amounts

def _compose(tokens: list[str]) -> int | None:
    """Words → integer (standard additive/multiplicative composition). None on any unknown/invalid token."""
    total = 0
    current = 0
    last_block = 0  # the block added by the previous scale word (for «هزار میلیارد»)
    last_scale = 0
    seen_number = False
    for tok in tokens:
        kind = _classify(tok)
        if kind == "A":
            continue
        if kind is None:
            return None
        seen_number = True
        if kind == "S":
            scale = _value(tok)
            if current == 0:
                if last_block and last_scale and last_scale < scale:
                    # «هزار میلیارد»: the previous block is itself multiplied.
                    total += last_block * scale - last_block
                    last_block *= scale
                    last_scale = scale
                    continue
                current = 1
            block = current * scale
            total += block
            last_block, last_scale = block, scale
            current = 0
        elif kind == "D":
            v = int(tok)
            if v >= 1000:
                total += v
            else:
                current += v
        else:
            current += _value(tok)
    if not seen_number:
        return None
    return total + current


@dataclass
class AmountResult:
    value: Decimal | None
    unit: str = "rial"  # rial | toman (value already converted to rial)
    ok: bool = False
    note: str = ""


def parse_amount_text(text: str | None) -> AmountResult:
    """«یک میلیارد و پانصد هزار ریال» → 1_000_500_000. تومان → ×10 (unit=toman). Unknown words → not ok."""
    tokens = _tokens(text or "")
    toman = any(t in _TOMAN_WORDS for t in tokens)
    words = [t for t in tokens if t not in _CURRENCY_WORDS]
    if not words:
        return AmountResult(None, note="empty")
    # Plain digit run («1534500000» or «1.534.500.000»).
    joined = "".join(words)
    if re.fullmatch(r"\d+(\.\d+)?", joined) and len(words) == 1:
        number = Decimal(joined)
    else:
        composed = _compose(words)
        if composed is None:
            return AmountResult(None, note="unknown words: " + " ".join(words))
        number = Decimal(composed)
    if toman:
        return AmountResult(number * 10, "toman", True)
    return AmountResult(number, "rial", True)


# ----------------------------------------------------------------------------- number groups / document numbers

def _continues(last: str, kind: str, had_and: bool) -> bool:
    """Can number word of class `kind` extend a group whose last word has class `last`?
    (هزار + چهارصد · چهارصد + پنج · چهل + «و» + هفت · دو + هزار · چهارصد + هزار). Zero/digit literals never extend."""
    if kind in ("Z", "D"):
        return False
    if last == "S":
        return kind in ("H", "T", "E", "U")
    if last == "H":
        return kind in ("T", "E", "U", "S")
    if last == "T":
        return (kind == "U" and had_and) or kind == "S"
    if last in ("E", "U"):
        return kind == "S"
    return False


def _segment_groups(tokens: list[str]) -> list[list[str]]:
    """Split spoken digits into number groups: «هزار و چهارصد و پنج | دو | صفر | چهل و هفت | یازده».
    A new group starts when two number words meet and the second can't continue the first."""
    groups: list[list[str]] = []
    cur: list[str] = []
    last = ""
    had_and = False
    for tok in tokens:
        kind = _classify(tok)
        if kind == "A":
            had_and = bool(cur)
            continue
        if kind is None:
            continue
        if cur and _continues(last, kind, had_and):
            cur.append(tok)
        else:
            if cur:
                groups.append(cur)
            cur = [tok]
        last = kind
        had_and = False
    if cur:
        groups.append(cur)
    return groups


@dataclass
class DocNumberResult:
    value: str | None
    ok: bool = False
    alternatives: list[str] = field(default_factory=list)
    note: str = ""


_DOC_RE = re.compile(r"14\d{8}")


def parse_doc_number(text: str | None) -> DocNumberResult:
    """«هزار و چهارصد و پنج دو صفر چهل و هفت یازده» → 1405004711 (10 digits starting with 14, the ناسین id shape).

    «دو صفر» is ambiguous (two zeros "00" vs digits "2","0" = "20"): the zero-run reading is primary because ناسین
    sequence numbers are zero-padded and small; the other reading is returned in `alternatives` for the reviewer."""
    raw = normalize_text(text)
    digits_only = re.sub(r"\D", "", raw)
    if digits_only and not re.search(r"[آ-ی]", raw):
        return DocNumberResult(digits_only, bool(_DOC_RE.fullmatch(digits_only)), note="digits")
    groups = _segment_groups(_tokens(raw))
    if not groups:
        return DocNumberResult(None, note="no number words")
    values: list[int | None] = [_compose(g) for g in groups]
    if any(v is None for v in values):
        return DocNumberResult(None, note="unparsable groups")
    kinds = ["Z" if g == ["صفر"] else "N" for g in groups]

    def digitwise() -> str:
        return "".join(str(v) for v in values)  # type: ignore[arg-type]

    def zero_run() -> str:
        out: list[str] = []
        i = 0
        while i < len(values):
            v = values[i]
            if kinds[i] == "N" and v is not None and 1 <= v <= 9 and i + 1 < len(values) and kinds[i + 1] == "Z":
                out.append("0" * v)  # «دو صفر» = 00
                i += 2
                continue
            out.append(str(v))
            i += 1
        return "".join(out)

    primary, other = zero_run(), digitwise()
    candidates = [c for c in dict.fromkeys([primary, other]) if _DOC_RE.fullmatch(c)]
    if candidates:
        return DocNumberResult(candidates[0], True, candidates[1:])
    return DocNumberResult(primary, False, [other] if other != primary else [], note="not a 10-digit 14xxxxxxxx number")


# ----------------------------------------------------------------------------- jalali dates

@dataclass
class DateResult:
    year: int | None
    month: int | None
    day: int | None
    ok: bool = False
    year_assumed: bool = False
    note: str = ""

    @property
    def text(self) -> str | None:
        if self.ok and self.year and self.month and self.day:
            return f"{self.year:04d}/{self.month:02d}/{self.day:02d}"
        return None


def _month_len(year: int, month: int) -> int:
    from app.features.technical_office.jalali import month_length

    return month_length(year, month)


def _ordinal_to_cardinal(tokens: list[str]) -> list[str]:
    out: list[str] = []
    inv = {1: "یک", 2: "دو", 3: "سه", 4: "چهار", 5: "پنج", 6: "شش", 7: "هفت", 8: "هشت", 9: "نه", 10: "ده",
           11: "یازده", 12: "دوازده", 13: "سیزده", 14: "چهارده", 15: "پانزده", 16: "شانزده", 17: "هفده",
           18: "هجده", 19: "نوزده", 20: "بیست", 30: "سی"}
    for tok in tokens:
        if tok in ("ام", "م", "اُم"):
            continue  # «سی ام» (30th) arrives as «سی» + «ام» once the half-space is normalised
        if tok in _ORDINALS:
            out.append(inv[_ORDINALS[tok]])
        elif tok.endswith("م") and tok[:-1] in _UNITS | _TEENS | _TENS and _classify(tok[:-1]):
            out.append(tok[:-1])  # «بیست‌و‌یکم» split by STT into «یک» + «م»
        else:
            out.append(tok)
    return out


def parse_jalali_date_words(text: str | None, default_year: int | None = None) -> DateResult:
    """«بیست و یکم مهرماه هزار و چهارصد و پنج» → 1405/07/21. Digit forms («1405/07/21», «21 مهر 1405») work too.
    A missing year falls back to `default_year` (flagged `year_assumed`)."""
    raw = normalize_text(text)
    if not raw:
        return DateResult(None, None, None, note="empty")
    m = re.search(r"(\d{4})\s*[/.]\s*(\d{1,2})\s*[/.]\s*(\d{1,2})", (text or "").translate(_DIGIT_TABLE))
    if m:
        y, mo, d = (int(g) for g in m.groups())
        ok = 1300 <= y <= 1500 and 1 <= mo <= 12 and 1 <= d <= _month_len(y, mo)
        return DateResult(y, mo, d, ok, note="" if ok else "invalid numeric date")
    tokens = _tokens(raw.replace("ماه", " ماه "))
    tokens = [t for t in tokens if t != "ماه"]
    month_idx = next((i for i, t in enumerate(tokens) if t in _MONTHS), None)
    if month_idx is None:
        return _numeric_spoken_date(tokens, default_year)
    month = _MONTHS[tokens[month_idx]]
    day_tokens = _ordinal_to_cardinal([t for t in tokens[:month_idx] if t not in _DATE_FILLER or t == "و"])
    year_tokens = [t for t in tokens[month_idx + 1:] if t not in _DATE_FILLER or t == "و"]
    day = _compose(day_tokens) if day_tokens else None
    if day is None:
        return DateResult(None, month, None, note="day not understood")
    year: int | None = None
    assumed = False
    if year_tokens:
        year = _year_from_value(_compose(year_tokens))
    if year is None:
        if default_year is None:
            return DateResult(None, month, day, note="year missing")
        year, assumed = default_year, True
    ok = 1300 <= year <= 1500 and 1 <= day <= _month_len(year, month)
    return DateResult(year, month, day, ok, assumed, "" if ok else "day out of range")


def _year_from_value(value: int | None) -> int | None:
    """Spoken year → full year: 1405 · «چهارصد و پنج» (405) → 1405 · «پنج» (5) → 1405."""
    if value is None:
        return None
    if value >= 1300:
        return value
    if 100 <= value <= 499:
        return 1000 + value
    if 0 <= value <= 99:
        return 1400 + value
    return None


def _numeric_spoken_date(tokens: list[str], default_year: int | None) -> DateResult:
    """«سه هفت و چهارصد و پنج» = 3/7/1405: day, month (as numbers) and optionally the year, no month name spoken."""
    words = _ordinal_to_cardinal([t for t in tokens if t not in _DATE_FILLER or t == "و"])
    values = [_compose(g) for g in _segment_groups(words)]
    first = _date_from_values(values, default_year)
    if first.ok:
        return first
    # «بیست و یک هفت هزار و چهارصد و پنج»: «هفت هزار» is greedily one number — retry with the month cut off before «هزار».
    if "هزار" in words:
        k = words.index("هزار")
        if k >= 2:
            day_part = [w for w in words[: k - 1] if w != "و"]
            alt = _date_from_values([_compose(day_part), _compose([words[k - 1]]), _compose(words[k:])], default_year)
            if alt.ok:
                return alt
    return first


def _date_from_values(values: list[int | None], default_year: int | None) -> DateResult:
    if len(values) not in (2, 3) or any(v is None for v in values):
        return DateResult(None, None, None, note="no month name")
    day, month = values[0], values[1]
    year = _year_from_value(values[2]) if len(values) == 3 else None
    assumed = False
    if year is None:
        if len(values) == 3 or default_year is None:
            return DateResult(None, month, day, note="year not understood")
        year, assumed = default_year, True
    ok = day is not None and month is not None and 1300 <= year <= 1500 and 1 <= month <= 12 and 1 <= day <= _month_len(year, month)
    return DateResult(year, month, day, ok, assumed, "numeric spoken date" if ok else "numeric date out of range")


_DOC_KEYWORDS = {"فرعی", "سند", "ناسین"}
_DOC_SKIP = {"شماره", "شمار", "به", "نمره", "کد"}


def find_doc_number_words(text: str | None) -> str | None:
    """Deterministic fallback when the model returns no document number: look for «… فرعی / سند …» in the transcript
    and take the run of number words right after it («شماره فرعی هزار و چهارصد و پنج دو صفر چهل و سه صفر سه پروژه …»).
    Returns the words only when they parse as a valid 14xxxxxxxx number."""
    tokens = _tokens(text or "")
    for i, tok in enumerate(tokens):
        if tok not in _DOC_KEYWORDS:
            continue
        j = i + 1
        while j < len(tokens) and tokens[j] in _DOC_SKIP:
            j += 1
        run: list[str] = []
        while j < len(tokens):
            kind = _classify(tokens[j])
            if kind is None:
                break
            if kind == "A" and not (j + 1 < len(tokens) and _classify(tokens[j + 1]) not in (None, "A")):
                break  # a trailing «و» belongs to the next sentence
            run.append(tokens[j])
            j += 1
        if run and parse_doc_number(" ".join(run)).ok:
            return " ".join(run)
    return None

