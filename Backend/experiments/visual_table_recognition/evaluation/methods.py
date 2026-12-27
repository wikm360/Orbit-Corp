"""Turn every method into the same shape and save it to outputs/predictions/rows/<method>/<page_id>.json:

  grid methods  [{"y0","y1","cells":[text per column, RIGHTMOST first]}]   (+ "assignment" counts)
  line methods  [{"desc","qty","unit_raw"}]                                 (A and C: output of the production parser)

Nothing in the production code is edited. Method C replaces the text engine of the production extractor in memory."""

import logging
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

logging.disable(logging.CRITICAL)
import pymupdf  # noqa: E402
import pypdf  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402

from evaluation import anchors  # noqa: E402
from extractors import geometry, pdf_text, pdfium_geometry  # noqa: E402
from matching.row_reconstruction import build_grid  # noqa: E402
from matching.word_cell_assignment import overlap  # noqa: E402

from app.features.volume_report.extraction import pdf_extractor as P  # noqa: E402
from app.features.volume_report.extraction.normalize import Lexicon  # noqa: E402
from app.features.volume_report.extraction.runner import extract_file  # noqa: E402

PAGES = common.manifest()
ROWS = common.PRED / "rows"
MODELS = ["slanet_plus", "slanet_plus_band", "tatr_all", "tatr_all_band", "tatr_fin", "cells_wired", "cells_wireless",
          "tableformer_v1", "tableformer_v1_match", "tableformer_v2"]


def words_of(page):
    return common.load_json(common.DATA / "text" / f"{page['id']}.json")["pymupdf"]


def save(method, page, rows, seconds, **extra):
    common.save_json(ROWS / method / f"{page['id']}.json", {"rows": rows, "seconds": round(seconds, 4), **extra})


def grid_rows(table, words):
    if table is None:
        return [], {}
    built = build_grid(table, words)
    rows = [{"y0": y[0], "y1": y[1], "cells": cells} for cells, y in zip(built["rows"], built["row_y"]) if y]
    top, bottom = table["bbox"][1], table["bbox"][3]
    inside = [i for i, w in enumerate(words) if top <= (w["bbox"][1] + w["bbox"][3]) / 2 <= bottom]
    status = built["assignment"]["status"]
    counts = {k: sum(status[i] == k for i in inside) for k in ("inside", "ambiguous", "unassigned")}
    counts["outside_table"] = len(words) - len(inside)
    return sorted(rows, key=lambda r: r["y0"]), counts


# ---------------------------------------------------------------- no-ML structures
def run_geometry():
    docs = {}
    for page in PAGES:
        if page["file"] not in docs:
            path = common.BACKEND / page["file"]
            docs[page["file"]] = (pdfium.PdfDocument(path), pymupdf.open(path), pypdf.PdfReader(path))
        pm, mu, reader = docs[page["file"]]
        words = words_of(page)
        for name, make in (("lines", geometry.lines_table), ("text_rows", geometry.text_rows_table)):
            t0 = time.perf_counter()
            table = make(pm[page["page"] - 1], words)
            rows, counts = grid_rows(table, words)
            save(name, page, rows, time.perf_counter() - t0, assignment=counts, table=table)
        t0 = time.perf_counter()
        try:
            table = geometry.find_tables(mu[page["page"] - 1])
        except Exception as exc:  # recorded per page
            table = None
            print("find_tables", page["id"], exc)
        rows, counts = grid_rows(table, words)
        save("find_tables", page, rows, time.perf_counter() - t0, assignment=counts, table=table)

        # B: the earlier vector-line prototype, pdfium text
        t0 = time.perf_counter()
        pp = reader.pages[page["page"] - 1]
        chunks = []

        def visitor(text, cm, tm, font, size, chunks=chunks, pp=pp):
            s = P._clean_word(text)
            if s:
                x, y = P._page_xy(cm, tm, pp.rotation)
                chunks.append((x, y, s))

        rows = []
        try:
            P._repair_page_fonts(pp)
            pp.extract_text(visitor_text=visitor)
            pg = pm[page["page"] - 1]
            result = pdfium_geometry.grid(pg, chunks)
            left, _, _, top = pg.get_cropbox()
            rot = pg.get_rotation() % 360
            if result:
                for cells, (hi, lo, _) in zip(*result):
                    a, b = (top - hi, top - lo) if rot == 0 else (-hi - left, -lo - left)
                    rows.append({"y0": a + 2, "y1": b - 2, "cells": cells, "loose": True})
        except Exception as exc:
            print("B", page["id"], type(exc).__name__, exc)
        save("pdfium_lines", page, sorted(rows, key=lambda r: r["y0"]), time.perf_counter() - t0)


# ---------------------------------------------------------------- vision models and hybrids
def run_models():
    for name in MODELS:
        folder = common.PRED / name
        if not folder.exists():
            print("missing predictions", name)
            continue
        for page in PAGES:
            path = folder / f"{page['id']}.json"
            if not path.exists():
                save(name, page, [], 0.0, failed=True)
                continue
            pred = common.load_json(path)
            words = words_of(page)
            t0 = time.perf_counter()
            tables = [t for t in pred["tables"] if t["cells"]]
            table = max(tables, key=lambda t: overlap(t["bbox"], t["bbox"])) if tables else None
            if table and name == "tableformer_v1_match":
                rows, counts = grid_rows(table, [])
                rows = matched_rows(table)
            else:
                rows, counts = grid_rows(table, words)
            save(name, page, rows, pred["seconds"] + time.perf_counter() - t0, assignment=counts)

            # hybrid: columns from the PDF's ruling lines, rows from the model
            if table and name != "tableformer_v1_match":
                pm = pdfium.PdfDocument(common.BACKEND / page["file"])
                vertical, _ = geometry.ruling_lines(pm[page["page"] - 1])
                edges = geometry.column_edges(vertical)
                spans = sorted((r["bbox"][1], r["bbox"][3]) for r in table["rows"])
                if len(edges) >= 3 and spans:
                    hybrid = geometry.make_table(edges, spans)
                    rows, counts = grid_rows(hybrid, words)
                    save(f"hybrid_{name}", page, rows, pred["seconds"] + time.perf_counter() - t0, assignment=counts)
                else:
                    save(f"hybrid_{name}", page, [], pred["seconds"], failed=True)


def matched_rows(table):
    """Docling's own text-to-cell matching (cell["model_text"])."""
    n_cols = max(c["column_id"] + c["column_span"] for c in table["cells"])
    rows: dict[int, dict] = {}
    for cell in table["cells"]:
        row = rows.setdefault(cell["row_id"], {"y0": 1e9, "y1": -1e9, "cells": [None] * n_cols})
        if cell["row_span"] == 1:
            row["y0"], row["y1"] = min(row["y0"], cell["bbox"][1]), max(row["y1"], cell["bbox"][3])
        text = cell.get("model_text")
        if text:
            row["cells"][n_cols - 1 - cell["column_id"]] = text
    return sorted((r for r in rows.values() if r["y0"] < r["y1"]), key=lambda r: r["y0"])


# ---------------------------------------------------------------- A and C through the production parser
class MuPage:
    """Looks enough like a pypdf page for extract_pdf_page_grid; all text comes from PyMuPDF, already upright."""

    rotation = 0

    def __init__(self, page):
        self.height = page.rect.height
        self.segments = []  # (x0, x1, y_up, size, text) one per cell-sized run of words
        lines: dict[tuple, list] = {}
        for w in pdf_text.pymupdf_words(page):
            lines.setdefault((w["block"], w["line"]), []).append((w["word"], pymupdf.Rect(w["bbox"]), w["text"]))
        for items in lines.values():
            items.sort()
            run: list = []
            for _, rect, text in items:
                if run:
                    prev = run[-1][0]
                    if max(rect.x0 - prev.x1, prev.x0 - rect.x1) > 0.6 * prev.height:
                        self._add(run)
                        run = []
                run.append((rect, text))
            if run:
                self._add(run)

    def _add(self, run):
        x0, x1 = min(r.x0 for r, _ in run), max(r.x1 for r, _ in run)
        base = max(r.y1 for r, _ in run)
        self.segments.append((x0, x1, self.height - base, run[0][0].height * 0.7, P._clean_word(" ".join(t for _, t in run))))

    def extract_text(self, visitor_text=None, **_):
        for x0, _, y, size, text in sorted(self.segments, key=lambda s: (-s[2], s[0])):
            visitor_text(text, [1, 0, 0, 1, 0, 0], [1, 0, 0, 1, x0, y], None, size)
        return ""

    def spans(self):
        # _cluster_tjs_rows expects visual order; _to_logical_rtl is its own inverse
        return [types.SimpleNamespace(tx=x0, ty=y, displaced_tx=x1, txt=P._to_logical_rtl(text), font_height=size, rotated=False)
                for x0, x1, y, size, text in self.segments]


def run_lines():
    lex = Lexicon.from_seed()
    for page in PAGES:
        lines = common.load_json(common.DATA / "baseline_a" / f"{page['id']}.json")
        save("pypdf_current", page, lines, 0.0)

    original_grid, original_spans, original_repair = P.extract_pdf_page_grid, P._extract_tjs_spans, P._repair_page_fonts
    documents, current = {}, {}

    def mu_grid(pypdf_page):
        fake = MuPage(documents[current["file"]][pypdf_page.page_number])
        P._extract_tjs_spans = lambda page: page.spans() if isinstance(page, MuPage) else original_spans(page)
        P._repair_page_fonts = lambda page: None
        try:
            return original_grid(fake)
        finally:
            P._extract_tjs_spans, P._repair_page_fonts = original_spans, original_repair

    P.extract_pdf_page_grid = mu_grid
    try:
        for file in sorted({p["file"] for p in PAGES}):
            documents[file] = pymupdf.open(common.BACKEND / file)
            current["file"] = file
            t0 = time.perf_counter()
            try:
                result = extract_file(str(common.BACKEND / file), lex)
                sheets = {s.sheet_name: s for s in result.sheets if s.status == "ok"}
            except Exception as exc:  # recorded per file
                print("C", file, type(exc).__name__, exc)
                sheets = {}
            own = [p for p in PAGES if p["file"] == file]
            seconds = (time.perf_counter() - t0) / len(own)
            for page in own:
                sheet = sheets.get(page["sheet"])
                lines = [{"desc": l.description_raw, "qty": str(l.quantity), "unit_raw": l.unit_raw}
                         for l in sheet.lines] if sheet else []
                save("pymupdf_current_logic", page, lines, seconds, failed=sheet is None)
    finally:
        P.extract_pdf_page_grid = original_grid


if __name__ == "__main__":
    steps = sys.argv[1:] or ["lines", "geometry", "models"]
    for step in steps:
        {"lines": run_lines, "geometry": run_geometry, "models": run_models}[step]()
        print("done", step)
