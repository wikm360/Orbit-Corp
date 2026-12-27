"""Second reading of a PDF income page: cell geometry from the page's own ruling lines (PyMuPDF `find_tables`), text from
PyMuPDF words. No OCR, no model.

`pdf_extractor` guesses column borders from the distance between pypdf text chunks, which cuts descriptions in the middle of
a word ("اجرای آسفال|ت بیندر") and loses the rest. Here a word belongs to the cell it is drawn in. This reading only
replaces the rows of an income page when `rejection_reason` finds it at least as complete as the pypdf one; site name,
basis, totals, EVM and every other sheet kind still come from `pdf_extractor`."""

import logging
import re
import threading
import unicodedata
from collections import Counter
from functools import partial
from pathlib import Path
from typing import Any

from app.features.volume_report.extraction.income_parser import ParsedSheet
from app.features.volume_report.extraction.workbook import MAX_ROWS, Rows

logger = logging.getLogger(__name__)

# MuPDF (and find_tables, which keeps module-level state) is not thread-safe; extraction runs in worker threads.
_LOCK = threading.Lock()

_ALEF = "اأإآ"
_LAM = "لﻝﻞﻟﻠ"
_ALEF_LAM = re.compile("[اأإآ]ل")
_NUMBER = re.compile(r"^\(?-?[\d۰-۹٠-٩]+([,،٬./٫][\d۰-۹٠-٩]+)*\)?$")
_EDGE_TOLERANCE = 2.0  # points: cell borders closer than this are one column border


def _clean(text: str) -> str:
    return unicodedata.normalize("NFKC", text).replace("ي", "ی").replace("ك", "ک").replace("ى", "ی").strip()


def lam_alef_pairs(chars: list[dict]) -> list[tuple[float, float, bool]]:
    """Every adjacent alef,lam of one text line as (x, y, is_ligature). Some fonts map the lam-alef glyph in visual order:
    it then comes out as a ZERO-WIDTH alef followed by the lam that carries the glyph box. A real "ال" has two boxes."""
    pairs = []
    for first, second in zip(chars, chars[1:]):
        if first["c"] in _ALEF and second["c"] in _LAM:
            box = second["bbox"]
            pairs.append(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, first["bbox"][2] - first["bbox"][0] < 0.05))
    return pairs


def fix_lam_alef(text: str, box: tuple[float, float, float, float], pairs: list[tuple[float, float, bool]]) -> str:
    """Swap exactly the "ال" occurrences of a word that were drawn as one ligature (i-th occurrence = i-th pair in its box)."""
    inside = [ligature for x, y, ligature in pairs if box[0] - 0.5 <= x <= box[2] + 0.5 and box[1] <= y <= box[3]]
    matches = list(_ALEF_LAM.finditer(text))
    if not any(inside) or len(matches) != len(inside):
        return text
    chars = list(text)
    for match, ligature in zip(matches, inside):
        if ligature:
            i = match.start()
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
    return "".join(chars)


def _page_words(page: Any) -> list[dict]:
    import pymupdf

    pairs = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            pairs.extend(lam_alef_pairs([ch for span in line["spans"] for ch in span["chars"]]))
    words = []
    for x0, y0, x1, y1, text, block, line, word in page.get_text("words"):
        text = fix_lam_alef(_clean(text), (x0, y0, x1, y1), pairs)
        if text.strip("\u200c"):
            box = pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix  # to the page as displayed
            box.normalize()
            words.append({"text": text, "bbox": (box.x0, box.y0, box.x1, box.y1), "line": (block, line), "word": word})
    return words


def cell_text(words: list[dict]) -> str:
    """Logical reading order of one cell. MuPDF returns each word, and the words of one PDF line, already in reading order;
    separate PDF lines sharing a visual line are ordered right to left. Two numbers in one cell mean two rows or columns ran
    together: they are kept apart so they can never be read as one quantity."""
    visual: list[tuple[float, list[dict]]] = []
    for word in sorted(words, key=lambda w: (w["bbox"][1] + w["bbox"][3]) / 2):
        middle = (word["bbox"][1] + word["bbox"][3]) / 2
        if visual and middle - visual[-1][0] <= max(2.0, (word["bbox"][3] - word["bbox"][1]) * 0.45):
            visual[-1][1].append(word)
        else:
            visual.append((middle, [word]))
    ordered = []
    for _, line in visual:
        segments: dict[Any, list[dict]] = {}
        for word in line:
            segments.setdefault(word["line"], []).append(word)
        for segment in sorted(segments.values(), key=lambda seg: -max(w["bbox"][2] for w in seg)):
            ordered.extend(w["text"] for w in sorted(segment, key=lambda w: w["word"]))
    numbers = len(ordered) > 1 and all(_NUMBER.match(text) for text in ordered)
    return (" / " if numbers else " ").join(ordered)


def _cluster(values: list[float]) -> list[float]:
    groups: list[list[float]] = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= _EDGE_TOLERANCE:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [sum(g) / len(g) for g in groups]


def build_grid(table_rows: list[list[tuple[float, float, float, float]]], words: list[dict]) -> Rows:
    """Cell boxes (displayed page, one list per table row) + words -> grid. Column 0 is the RIGHTMOST column, as in the
    Excel originals of these sheets."""
    boxes = [box for row in table_rows for box in row]
    if not boxes:
        return []
    edges = _cluster([b[0] for b in boxes] + [b[2] for b in boxes])
    members: dict[tuple, list[dict]] = {}
    for word in words:
        x = (word["bbox"][0] + word["bbox"][2]) / 2
        y = (word["bbox"][1] + word["bbox"][3]) / 2
        holding = [b for b in boxes if b[0] <= x <= b[2] and b[1] <= y <= b[3]]
        if holding:
            members.setdefault(min(holding, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), []).append(word)
    grid: Rows = []
    for row in table_rows:
        cells: list[Any] = [None] * max(1, len(edges) - 1)
        for box in row:
            if box not in members:
                continue
            right = min(range(len(edges)), key=lambda i: abs(edges[i] - box[2]))
            column = max(0, len(edges) - 1 - right)
            text = cell_text(members[box])
            cells[column] = text if cells[column] is None else f"{cells[column]} {text}"
        grid.append(cells)
    return grid


def _read_page(path: str, index: int) -> Rows | None:
    import pymupdf

    try:
        with _LOCK, pymupdf.open(path) as document:
            page = document[index]
            table_rows = []
            for table in sorted(page.find_tables().tables, key=lambda t: t.bbox[1]):
                for row in table.rows:
                    boxes = []
                    for cell in row.cells:
                        if cell:
                            box = pymupdf.Rect(cell) * page.rotation_matrix
                            box.normalize()
                            boxes.append((box.x0, box.y0, box.x1, box.y1))
                    table_rows.append(boxes)
            return build_grid(table_rows, _page_words(page))[:MAX_ROWS] or None
    except Exception as exc:  # the pypdf reading is still there
        logger.warning("Table reader failed on page %d of %s: %s", index + 1, Path(path).name, exc)
        return None


def page_loader(path: str, index: int):
    """Lazy: find_tables costs most of a second per page, so only pages that are read as income pay it."""
    return partial(_read_page, path, index)


def _letters(text: str) -> Counter:
    return Counter(ch for ch in text if ch.isalnum())


def rejection_reason(current: ParsedSheet, table: ParsedSheet) -> str | None:
    """None when the table reading may replace the current (pypdf) one. Conservative on purpose: losing a quantity is worse
    than keeping a cut description."""
    if table.status != "ok" or not table.lines:
        return "no_table"
    if any("\ufffd" in line.description_raw for line in table.lines):
        return "garbled_text"
    if current.status != "ok" or not current.lines:
        return None
    if Counter(line.quantity for line in current.lines) - Counter(line.quantity for line in table.lines):
        return "missing_quantity"
    # Fonts only pypdf has been taught to repair come out as other letters here: the letters pypdf read in a row must
    # (nearly) all be in the same row of the table reading, which may well have more of them.
    by_quantity: dict = {}
    for line in table.lines:
        by_quantity.setdefault(line.quantity, []).append(_letters(line.description_norm))
    poor = 0
    for line in current.lines:
        mine = _letters(line.description_norm)
        best = max(by_quantity[line.quantity], key=lambda other: sum((mine & other).values()))
        if sum((mine & best).values()) < 0.7 * sum(mine.values()):
            poor += 1
        by_quantity[line.quantity].remove(best)
    if poor > 0.1 * len(current.lines):
        return "different_text"
    known = lambda sheet: sum(line.unit_norm != "other" for line in sheet.lines)  # noqa: E731
    if known(table) < known(current):
        return "lost_units"
    return None
