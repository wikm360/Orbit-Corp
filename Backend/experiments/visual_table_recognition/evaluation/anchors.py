"""Data-row anchors that do not depend on any table structure: the unit word of each row in the unit column, found in the
PyMuPDF text layer. Used (a) as a proxy for row detection quality and (b) to place ground-truth rows on the page."""

import re
import statistics

UNIT_WORD = re.compile(r"^(متر|مترمربع|مترمکعب|مترطول|کیلوگرم|کیلو|عدد|تن|دستگاه|مقطوع|ساعت|درصد|اصله|دفعه|چال|m|m2|m3)([-–_].*)?$")
NUMBER = re.compile(r"^-?[\d۰-۹٠-٩]+([,،٬./][\d۰-۹٠-٩]+)*$")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def centre(word):
    box = word["bbox"]
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def number(text: str) -> float | None:
    text = text.translate(DIGITS).replace("،", ",").replace("٬", ",").replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def find(words: list[dict]) -> list[dict]:
    """-> [{"y", "unit_x", "qty" (float|None), "unit"}] top to bottom; empty when no unit column can be identified."""
    candidates = [w for w in words if UNIT_WORD.match(w["text"])]
    numbers = [w for w in words if NUMBER.match(w["text"])]

    def right_number(unit):
        ux, uy = centre(unit)
        height = unit["bbox"][3] - unit["bbox"][1]
        near = [w for w in numbers if 0 < centre(w)[0] - ux < 75 and abs(centre(w)[1] - uy) <= max(6.0, height * 1.1)]
        return min(near, key=lambda w: centre(w)[0] - ux + 3 * abs(centre(w)[1] - uy)) if near else None

    def left_value(unit):
        ux, uy = centre(unit)
        return any(0 < ux - centre(w)[0] < 110 and abs(centre(w)[1] - uy) <= 8 and (NUMBER.match(w["text"]) or "ریال" in w["text"])
                   for w in words)

    clusters: list[list[dict]] = []
    for word in sorted(candidates, key=lambda w: centre(w)[0]):
        if clusters and centre(word)[0] - statistics.mean(centre(w)[0] for w in clusters[-1]) <= 22:
            clusters[-1].append(word)
        else:
            clusters.append([word])
    scored = [(sum(1 for w in c if right_number(w) or left_value(w)), c) for c in clusters]
    if not scored:
        return []
    score, column = max(scored, key=lambda t: t[0])
    if score == 0:
        return []
    unit_x = statistics.median(centre(w)[0] for w in column)
    anchors: list[dict] = []
    for word in sorted(column, key=lambda w: centre(w)[1]):
        _, y = centre(word)
        height = word["bbox"][3] - word["bbox"][1]
        if anchors and y - anchors[-1]["y"] < height * 1.15 and not right_number(word):
            continue  # second line of a wrapped unit
        qty = right_number(word)
        anchors.append({"y": y, "unit_x": unit_x, "unit": word["text"], "qty": number(qty["text"]) if qty else None,
                        "height": height})
    return anchors
