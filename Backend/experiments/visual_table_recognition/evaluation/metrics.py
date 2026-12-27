"""Text normalisation and description / row metrics. Stdlib only."""

import difflib
import re
import unicodedata

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize(text: str | None) -> str:
    """Differences that are NOT reading errors are removed: letter variants, digit script, punctuation, ZWNJ, spacing
    between a number and a Persian word, and the visual/logical ambiguity of "70*30"."""
    text = unicodedata.normalize("NFKC", str(text or "")).translate(DIGITS)
    text = text.replace("ي", "ی").replace("ك", "ک").replace("ى", "ی").replace("أ", "ا")
    text = re.sub(r"[‌‍‎‏ـً-ٟ]", "", text)
    text = re.sub(r"[.,،؛:()\[\]«»\"'_/\\-]", " ", text)
    text = re.sub(r"(\d+)\s*\*\s*(\d+)", lambda m: "*".join(sorted(m.groups())), text)
    text = re.sub(r"(?<=\d)(?=[آ-ی])|(?<=[آ-ی])(?=\d)", " ", text)
    return " ".join(text.split())


def distance(a, b) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def compare(predicted: str | None, truth: str) -> dict:
    pred, true = normalize(predicted), normalize(truth)
    words, tokens = true.split(), pred.split()
    joined_pred, joined_true = "".join(tokens), "".join(words)
    missing = [w for w in words if w not in tokens and w not in joined_pred]
    split = [w for w in words if w not in tokens and w in joined_pred]
    matcher = difflib.SequenceMatcher(a=joined_true, b=joined_pred, autojunk=False)
    lost = sum(i2 - i1 for tag, i1, i2, _, _ in matcher.get_opcodes() if tag in ("delete", "replace"))
    extra = sum(j2 - j1 for tag, _, _, j1, j2 in matcher.get_opcodes() if tag in ("insert", "replace"))
    return {
        "exact": pred == true,
        "chars_ok": joined_pred == joined_true,
        "empty": not pred,
        "incomplete": lost > 0,
        "extra_text": extra > 0,
        "cer": min(1.0, distance(true, pred) / max(1, len(true))),
        "wer": min(1.0, distance(words, tokens) / max(1, len(words))),
        "words": len(words), "missing_words": len(missing), "split_words": len(split),
    }


def number(value) -> float | None:
    """First-largest number inside a cell such as "ریال 2,058,547"."""
    if value is None:
        return None
    text = str(value).translate(DIGITS).replace("،", ",").replace("٬", ",")
    found = [float(t.replace(",", "")) for t in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text) if t.replace(",", "").strip("-")]
    return max(found, key=abs) if found else None


def same_quantity(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return False
    return any(abs(a * k - b) < 1e-3 for k in (1, 1000, 0.001))
