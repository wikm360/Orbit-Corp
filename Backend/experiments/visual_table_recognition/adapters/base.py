"""Shared by every model adapter. Stdlib + PIL only so it runs inside each model's isolated environment.

Canonical prediction (PDF points, displayed page, top-left origin):
  {"page_id", "seconds", "tables": [{"bbox", "rows": [{"row_id","bbox"}], "columns": [{"column_id","bbox"}],
   "cells": [{"row_id","column_id","bbox","row_span","column_span"}]}]}
Columns are numbered left to right, rows top to bottom."""

import json
import logging
import os
import resource
import statistics
import sys
import time
import traceback
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "outputs" / "data"
PRED = HERE / "outputs" / "predictions"
PAD = 10  # pixels around a detected table


def pages(limit: int | None = None) -> list[dict]:
    items = json.loads((DATA / os.environ.get("VTR_MANIFEST", "manifest.json")).read_text(encoding="utf-8"))
    return items[:limit] if limit else items


def image_of(page: dict) -> Image.Image:
    return Image.open(DATA / page["image"]).convert("RGB")


def detection_of(page: dict) -> list[float] | None:
    """Table box (image pixels) found by the TATR detection model; None -> use the whole page."""
    path = PRED / "detect" / f"{page['id']}.json"
    if not path.exists():
        return None
    scale = page["dpi"] / 150  # the boxes were measured on the 150 DPI renders
    return [v * scale for v in json.loads(path.read_text())["bbox_px"]]


def table_crop(page: dict) -> tuple[Image.Image, float, float]:
    image = image_of(page)
    box = detection_of(page)
    if box is None:
        return image, 0.0, 0.0
    x0, y0 = max(0, box[0] - PAD), max(0, box[1] - PAD)
    x1, y1 = min(image.width, box[2] + PAD), min(image.height, box[3] + PAD)
    return image.crop((int(x0), int(y0), int(x1), int(y1))), float(int(x0)), float(int(y0))


def bands(crop: Image.Image, ratio: float = 0.32, overlap: float = 0.25):
    """Horizontal strips of a dense wide table so that rows survive the model's downscaling. Yields (strip, y_offset)."""
    height = max(int(crop.width * ratio), 200)
    if crop.height <= height * 1.15:
        yield crop, 0
        return
    step, y = int(height * (1 - overlap)), 0
    while True:
        y1 = min(y + height, crop.height)
        yield crop.crop((0, y, crop.width, y1)), y
        if y1 >= crop.height:
            return
        y += step


def dedupe(intervals: list[tuple[float, float, float]], threshold: float = 0.5) -> list[tuple[float, float]]:
    """(start, end, score) -> non-overlapping intervals, higher score first (overlap measured on the smaller one)."""
    kept: list[tuple[float, float, float]] = []
    for a, b, score in sorted(intervals, key=lambda t: -t[2]):
        if all(max(0.0, min(b, d) - max(a, c)) <= threshold * max(1e-6, min(b - a, d - c)) for c, d, _ in kept):
            kept.append((a, b, score))
    return sorted((a, b) for a, b, _ in kept)


def table_from_grid(bbox, rows: list[tuple[float, float]], cols: list[tuple[float, float]], spans=()) -> dict:
    """rows/cols as intervals; every cell is their intersection. `spans` = boxes of merged cells."""
    x0, y0, x1, y1 = bbox
    cells = []
    for r, (top, bottom) in enumerate(rows):
        for c, (left, right) in enumerate(cols):
            cells.append({"row_id": r, "column_id": c, "bbox": [left, top, right, bottom], "row_span": 1, "column_span": 1})
    for sx0, sy0, sx1, sy1 in spans:
        rs = [r for r, (a, b) in enumerate(rows) if sy0 <= (a + b) / 2 <= sy1]
        cs = [c for c, (a, b) in enumerate(cols) if sx0 <= (a + b) / 2 <= sx1]
        if len(rs) * len(cs) <= 1:
            continue
        cells = [cell for cell in cells if not (cell["row_id"] in rs and cell["column_id"] in cs)]
        cells.append({"row_id": rs[0], "column_id": cs[0], "bbox": [cols[cs[0]][0], rows[rs[0]][0], cols[cs[-1]][1], rows[rs[-1]][1]],
                      "row_span": len(rs), "column_span": len(cs)})
    return {
        "bbox": [x0, y0, x1, y1],
        "rows": [{"row_id": i, "bbox": [x0, a, x1, b]} for i, (a, b) in enumerate(rows)],
        "columns": [{"column_id": i, "bbox": [a, y0, b, y1]} for i, (a, b) in enumerate(cols)],
        "cells": cells,
    }


def table_from_cells(bbox, cells: list[dict]) -> dict:
    """cells: {"row_id","column_id","row_span","column_span","bbox"} -> add row and column boxes (median of single cells)."""
    def axis(key, span, lo, hi):
        groups: dict[int, list[dict]] = {}
        for cell in cells:
            if cell[span] == 1:
                groups.setdefault(cell[key], []).append(cell)
        out = {}
        for index, group in groups.items():
            out[index] = (statistics.median(c["bbox"][lo] for c in group), statistics.median(c["bbox"][hi] for c in group))
        return out

    rows, cols = axis("row_id", "row_span", 1, 3), axis("column_id", "column_span", 0, 2)
    x0, y0, x1, y1 = bbox
    return {
        "bbox": list(bbox),
        "rows": [{"row_id": i, "bbox": [x0, a, x1, b]} for i, (a, b) in sorted(rows.items())],
        "columns": [{"column_id": i, "bbox": [a, y0, b, y1]} for i, (a, b) in sorted(cols.items())],
        "cells": cells,
    }


def to_points(table: dict, scale: float) -> dict:
    fix = lambda box: [round(v / scale, 2) for v in box]  # noqa: E731
    table["bbox"] = fix(table["bbox"])
    for key in ("rows", "columns", "cells"):
        for item in table[key]:
            item["bbox"] = fix(item["bbox"])
    return table


def run(name: str, load, predict, limit: int | None = None, only: list[str] | None = None) -> None:
    """load() -> model; predict(model, page) -> list of tables in image pixels. A failing page is logged and skipped."""
    out = PRED / (name + os.environ.get("VTR_SUFFIX", ""))
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=out / "run.log", level=logging.INFO, format="%(asctime)s %(message)s")
    t0 = time.perf_counter()
    model = load()
    load_s = time.perf_counter() - t0
    times, failures = [], []
    todo = [p for p in pages(limit) if not only or p["id"] in only]
    for page in todo:
        started = time.perf_counter()
        try:
            tables = predict(model, page)
            seconds = time.perf_counter() - started
            scale = page["dpi"] / 72
            payload = {"page_id": page["id"], "seconds": round(seconds, 3), "tables": [to_points(t, scale) for t in tables]}
            (out / f"{page['id']}.json").write_text(json.dumps(payload), encoding="utf-8")
            times.append(seconds)
        except Exception as exc:  # one bad page must not stop the experiment
            failures.append({"page": page["id"], "error": f"{type(exc).__name__}: {exc}"[:300]})
            logging.error("%s %s\n%s", page["id"], exc, traceback.format_exc())
    meta = {
        "name": name, "pages": len(todo), "ok": len(times), "failures": failures, "load_s": round(load_s, 2),
        "total_s": round(sum(times), 1), "median_page_s": round(statistics.median(times), 3) if times else None,
        "max_page_s": round(max(times), 3) if times else None,
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "python": sys.version.split()[0],
    }
    (out / "run_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "failures"}), "failures:", len(failures), failures[:2])
