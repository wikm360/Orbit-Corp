"""Three independent text layers, each as [{text, bbox:[x0,y0,x1,y1], block, line, word}] in canonical page space.
No OCR anywhere."""

import re
import unicodedata

import pymupdf
import pypdfium2.raw as pdfium_c


def clean(text: str) -> str:
    """Letter variants only; ZWNJ is kept (it is part of the word)."""
    text = unicodedata.normalize("NFKC", text).replace("ي", "ی").replace("ك", "ک").replace("ى", "ی")
    return text.strip()


ALEF = "اأإآ"
ALEF_LAM = re.compile("[اأإآ]ل")


def _lam_alef_pairs(page) -> list[tuple[float, float, bool]]:
    """Every adjacent alef,lam pair of the page as (x, y, is_ligature). A lam-alef glyph whose ToUnicode entry is in
    visual order comes out as a ZERO-WIDTH alef followed by the lam that carries the glyph box; real "ال" has two boxes."""
    pairs = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            chars = [ch for span in line["spans"] for ch in span["chars"]]
            for a, b in zip(chars, chars[1:]):
                if a["c"] in ALEF and b["c"] in "لﻝﻞﻟﻠ":
                    box = b["bbox"]
                    pairs.append(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, a["bbox"][2] - a["bbox"][0] < 0.05))
    return pairs


def _fix_lam_alef(text: str, box, pairs) -> str:
    """Swap exactly the occurrences that were drawn as one ligature (i-th "ال" of the word = i-th pair inside its box)."""
    inside = [zero for x, y, zero in pairs if box[0] - 0.5 <= x <= box[2] + 0.5 and box[1] <= y <= box[3]]
    matches = list(ALEF_LAM.finditer(text))
    if not any(inside) or len(matches) != len(inside):
        return text
    chars = list(text)
    for match, ligature in zip(matches, inside):
        if ligature:
            i = match.start()
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
    return "".join(chars)


def pymupdf_words(page, fix_ligatures: bool = True) -> list[dict]:
    """MuPDF gives coordinates in the unrotated page; rotation_matrix moves them to the displayed page."""
    out = []
    matrix = page.rotation_matrix
    pairs = _lam_alef_pairs(page) if fix_ligatures else []
    for x0, y0, x1, y1, text, block, line, word in page.get_text("words"):
        rect = pymupdf.Rect(x0, y0, x1, y1) * matrix
        rect.normalize()
        text = _fix_lam_alef(clean(text), (x0, y0, x1, y1), pairs)
        if text.strip("\u200c"):
            out.append({"text": text, "bbox": [rect.x0, rect.y0, rect.x1, rect.y1], "block": block, "line": line, "word": word})
    return out


def _upright(rotation: int):
    """pdfium page coordinates (unrotated, y up) -> displayed page, y down."""
    def convert(x, y, width, height):
        rot = rotation % 360
        if rot == 0:
            return x, height - y
        if rot == 90:
            return y, x
        if rot == 180:
            return width - x, y
        return height - y, width - x
    return convert


def pdfium_words(page) -> list[dict]:
    """Words built from pdfium characters: a word ends at whitespace, a jump in the character stream or a line change.
    Character order is pdfium's own (kept on purpose: this is one of the variables under test)."""
    textpage = page.get_textpage()
    convert = _upright(page.get_rotation())
    left, bottom, right, top = page.get_cropbox()
    width, height = right - left, top - bottom
    words, buf = [], []

    def flush():
        if not buf:
            return
        text = clean("".join(ch for ch, _ in buf))
        if text:
            boxes = [b for _, b in buf]
            words.append({
                "text": text, "bbox": [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)],
                "block": 0, "line": 0, "word": len(words),
            })
        buf.clear()

    for i in range(textpage.count_chars()):
        code = pdfium_c.FPDFText_GetUnicode(textpage.raw, i)
        char = chr(code)
        if code < 32 or char.isspace():
            flush()
            continue
        l, b, r, t = textpage.get_charbox(i, loose=True)
        xa, ya = convert(l - left, b - bottom, width, height)
        xb, yb = convert(r - left, t - bottom, width, height)
        box = [min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)]
        if buf:
            prev = buf[-1][1]
            same_line = abs((box[1] + box[3]) - (prev[1] + prev[3])) / 2 < 2.0
            gap = max(box[0] - prev[2], prev[0] - box[2])
            if not same_line or gap > max(1.0, (box[3] - box[1]) * 0.2):
                flush()
        buf.append((char, box))
    flush()
    return words


def pypdf_chunks(page) -> list[dict]:
    """What the production extractor sees: pypdf visitor chunks (only a start point is known, so the box is nominal)."""
    from app.features.volume_report.extraction import pdf_extractor as P

    P._repair_page_fonts(page)
    out = []
    height = float(page.mediabox.height) if not (page.rotation or 0) % 180 else float(page.mediabox.width)

    def visitor(text, cm, tm, font_dict, size):
        chunk = P._clean_word(text)
        if chunk:
            x, y = P._page_xy(cm, tm, page.rotation)
            out.append({"text": chunk, "bbox": [x, height - y - float(size or 6), x + 1, height - y], "block": 0, "line": 0, "word": len(out)})

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        pass
    return out
