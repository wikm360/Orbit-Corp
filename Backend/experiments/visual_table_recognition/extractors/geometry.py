"""Structures that use no ML, in the same canonical table form as the model adapters.

lines      vertical + horizontal ruling lines of the PDF (pdfium), a band split again when it holds several data lines
text_rows  columns from the ruling lines, rows from text baselines only (no horizontal lines, no model)
find_tables PyMuPDF's built-in table finder"""

import statistics

import pypdfium2.raw as pdfium_c

from extractors.pdf_text import _upright


def cluster(values, tolerance):
    groups = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tolerance:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def _merge(segments):
    """join collinear pieces [(position, start, end)] and keep the long ones"""
    groups, out = [], []
    for s in sorted(segments):
        if groups and s[0] - groups[-1][-1][0] <= 1.0:
            groups[-1].append(s)
        else:
            groups.append([s])
    for g in groups:
        pos = sum(x[0] for x in g) / len(g)
        spans = sorted((a, b) for _, a, b in g)
        a, b = spans[0]
        for a2, b2 in spans[1:]:
            if a2 <= b + 1.5:
                b = max(b, b2)
            else:
                out.append((pos, a, b))
                a, b = a2, b2
        out.append((pos, a, b))
    return [s for s in out if s[2] - s[1] > 6]


def ruling_lines(page):
    """-> (vertical [(x, top, bottom)], horizontal [(y, left, right)]) in canonical points."""
    convert = _upright(page.get_rotation())
    left, bottom, right, top = page.get_cropbox()
    width, height = right - left, top - bottom
    vertical, horizontal = [], []
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH]):
        l, b, r, t = obj.get_bounds()
        x1, y1 = convert(l - left, b - bottom, width, height)
        x2, y2 = convert(r - left, t - bottom, width, height)
        x0, x1 = sorted((x1, x2))
        y0, y1 = sorted((y1, y2))
        if x1 - x0 < 2 and y1 - y0 > 0.5:
            vertical.append(((x0 + x1) / 2, y0, y1))
        if y1 - y0 < 2 and x1 - x0 > 0.5:
            horizontal.append(((y0 + y1) / 2, x0, x1))
    return _merge(vertical), _merge(horizontal)


def column_edges(vertical):
    xs = cluster([v[0] for v in vertical], 2.0)
    cover = [sum(e - s for p, s, e in vertical if abs(p - x) <= 2) for x in xs]
    return [x for x, c in zip(xs, cover) if c >= 0.25 * max(cover)] if xs else []


def make_table(x_edges, rows):
    cells = [{"row_id": r, "column_id": c, "bbox": [x0, a, x1, b], "row_span": 1, "column_span": 1}
             for r, (a, b) in enumerate(rows) for c, (x0, x1) in enumerate(zip(x_edges, x_edges[1:]))]
    top, bottom = (rows[0][0], rows[-1][1]) if rows else (0, 0)
    return {"bbox": [x_edges[0], top, x_edges[-1], bottom],
            "rows": [{"row_id": i, "bbox": [x_edges[0], a, x_edges[-1], b]} for i, (a, b) in enumerate(rows)],
            "columns": [{"column_id": i, "bbox": [a, top, b, bottom]} for i, (a, b) in enumerate(zip(x_edges, x_edges[1:]))],
            "cells": cells}


def _text_lines(words):
    lines = []
    for w in sorted(words, key=lambda w: (w["bbox"][1] + w["bbox"][3]) / 2):
        cy = (w["bbox"][1] + w["bbox"][3]) / 2
        if lines and cy - lines[-1][0] <= 2.0:
            lines[-1][1].append(w)
        else:
            lines.append((cy, [w]))
    return lines


def _filled(line_words, x_edges):
    return {next((i for i, (a, b) in enumerate(zip(x_edges, x_edges[1:])) if a <= (w["bbox"][0] + w["bbox"][2]) / 2 < b), None)
            for w in line_words}


def split_bands(bands, x_edges, words):
    """A band holding two or more full data lines is really several rows (dashed / missing row borders)."""
    lines = _text_lines(words)
    out = []
    for top, bottom in bands:
        inside = [(y, ws) for y, ws in lines if top <= y < bottom]
        dense = [y for y, ws in inside if len(_filled(ws, x_edges)) >= 4]
        if len(dense) <= 1:
            out.append((top, bottom))
            continue
        cuts = [top] + [(a + b) / 2 for a, b in zip(dense, dense[1:])] + [bottom]
        out.extend(zip(cuts, cuts[1:]))
    return out


def lines_table(page, words):
    vertical, horizontal = ruling_lines(page)
    x_edges = column_edges(vertical)
    ys = cluster([h[0] for h in horizontal], 1.2)
    if len(x_edges) < 3 or len(ys) < 2:
        return None
    return make_table(x_edges, split_bands(list(zip(ys, ys[1:])), x_edges, words))


def text_rows_table(page, words):
    """Rows from the data lines alone: a full line starts a row, sparse (wrapped) lines join the nearest one."""
    vertical, _ = ruling_lines(page)
    x_edges = column_edges(vertical)
    if len(x_edges) < 3:
        return None
    lines = _text_lines(words)
    dense = [y for y, ws in lines if len(_filled(ws, x_edges)) >= 4]
    if len(dense) < 2:
        return None
    pitch = statistics.median(b - a for a, b in zip(dense, dense[1:]))
    cuts = [dense[0] - pitch / 2] + [(a + b) / 2 for a, b in zip(dense, dense[1:])] + [dense[-1] + pitch / 2]
    return make_table(x_edges, list(zip(cuts, cuts[1:])))


def find_tables(page):
    """PyMuPDF page -> the biggest table it finds, cells in canonical points."""
    found = page.find_tables()
    if not found.tables:
        return None
    table = max(found.tables, key=lambda t: t.row_count * t.col_count)
    matrix = page.rotation_matrix
    import pymupdf

    boxes = []
    for row in table.rows:
        for cell in row.cells:
            if cell:
                rect = pymupdf.Rect(cell) * matrix
                rect.normalize()
                boxes.append([rect.x0, rect.y0, rect.x1, rect.y1])
    if not boxes:
        return None
    xs = cluster([b[0] for b in boxes] + [b[2] for b in boxes], 2.0)
    ys = cluster([b[1] for b in boxes] + [b[3] for b in boxes], 1.2)
    nearest = lambda values, v: min(range(len(values)), key=lambda i: abs(values[i] - v))  # noqa: E731
    cells = []
    for b in boxes:
        c0, c1, r0, r1 = nearest(xs, b[0]), nearest(xs, b[2]), nearest(ys, b[1]), nearest(ys, b[3])
        cells.append({"row_id": r0, "column_id": c0, "row_span": max(1, r1 - r0), "column_span": max(1, c1 - c0), "bbox": b})
    rows = [{"row_id": i, "bbox": [xs[0], a, xs[-1], b]} for i, (a, b) in enumerate(zip(ys, ys[1:]))]
    cols = [{"column_id": i, "bbox": [a, ys[0], b, ys[-1]]} for i, (a, b) in enumerate(zip(xs, xs[1:]))]
    return {"bbox": [xs[0], ys[0], xs[-1], ys[-1]], "rows": rows, "columns": cols, "cells": cells}
