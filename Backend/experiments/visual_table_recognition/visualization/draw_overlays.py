"""One overlay per page per method: table box (black), rows (blue), columns (violet), cells with r/c ids, text words
coloured by assignment (green inside, orange near a border / in two cells, red unassigned) and, on ground-truth rows,
a red bar when the method's description is wrong (green when exact). Also writes a tiny outputs/overlays/index.html.

  python visualization/draw_overlays.py [method ...]"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from matching.word_cell_assignment import assign  # noqa: E402

PAGES = common.manifest()
ROWS = common.PRED / "rows"
COLOURS = {"inside": (0, 150, 60), "ambiguous": (235, 140, 0), "unassigned": (220, 0, 0)}
METHODS = ["pypdf_current", "pymupdf_current_logic", "pdfium_lines", "lines", "text_rows", "find_tables", "slanet_plus",
           "slanet_plus_band", "tatr_all", "tatr_all_band", "tatr_fin", "cells_wired", "cells_wireless", "tableformer_v1",
           "tableformer_v1_match", "tableformer_v2", "hybrid_tatr_all_band", "hybrid_cells_wired"]

per_row_path = common.REPORTS / "per_row.json"
PER_ROW = common.load_json(per_row_path) if per_row_path.exists() else {}
ITEMS = {i["n"]: i for i in common.load_json(common.DATA / "annotation" / "items.json")}
FONT = ImageFont.load_default(size=11)


def table_of(method: str, page: dict, saved: dict | None):
    if saved and saved.get("table"):
        return saved["table"]
    path = common.PRED / method / f"{page['id']}.json"
    if path.exists():
        tables = [t for t in common.load_json(path)["tables"] if t["cells"]]
        return tables[0] if tables else None
    if method.startswith("hybrid_") and saved:
        rows = saved["rows"]
        if rows:
            return {"bbox": None, "rows": [{"bbox": [0, r["y0"], page["width_pt"], r["y1"]]} for r in rows], "columns": [], "cells": []}
    return None


def draw(method: str, page: dict) -> Image.Image:
    scale = page["dpi"] / 72
    image = Image.open(common.DATA / page["image"]).convert("RGB")
    canvas = ImageDraw.Draw(image)
    px = lambda box: [v * scale for v in box]  # noqa: E731
    saved_path = ROWS / method / f"{page['id']}.json"
    saved = common.load_json(saved_path) if saved_path.exists() else None
    text = common.load_json(common.DATA / "text" / f"{page['id']}.json")
    words = text["pymupdf"]
    table = table_of(method, page, saved)
    note = f"{method}  {page['id']}"
    if method == "pypdf_current":
        for chunk in text["pypdf"]:  # pypdf only reports where a chunk starts
            x, y = chunk["bbox"][0] * scale, chunk["bbox"][3] * scale
            canvas.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(220, 0, 0))
        note += "  (dots = start of each pypdf chunk; no table structure)"
    elif table:
        cells = table["cells"]
        for cell in cells:
            canvas.rectangle(px(cell["bbox"]), outline=(150, 190, 230))
        for column in table["columns"]:
            canvas.rectangle(px(column["bbox"]), outline=(150, 60, 200))
        for i, row in enumerate(table["rows"]):
            box = px(row["bbox"])
            canvas.line([box[0], box[1], box[2], box[1]], fill=(0, 90, 220), width=1)
            canvas.line([box[0], box[3], box[2], box[3]], fill=(0, 90, 220), width=1)
            canvas.text((max(0, box[0] - 22), (box[1] + box[3]) / 2 - 6), f"r{i}", fill=(0, 90, 220), font=FONT)
        for cell in cells:
            box = px(cell["bbox"])
            canvas.text((box[0] + 1, box[1]), f"{cell['row_id']},{cell['column_id']}", fill=(130, 130, 130), font=FONT)
        if table.get("bbox"):
            canvas.rectangle(px(table["bbox"]), outline=(0, 0, 0), width=2)
        if cells:
            status = assign(words, cells)["status"]
            for word, kind in zip(words, status):
                canvas.rectangle(px(word["bbox"]), outline=COLOURS[kind])
            note += f"  unassigned={status.count('unassigned')} near-border={status.count('ambiguous')}"
    elif saved and saved["rows"] and "y0" in saved["rows"][0]:
        for i, row in enumerate(saved["rows"]):
            for y in (row["y0"], row["y1"]):
                canvas.line([0, y * scale, image.width, y * scale], fill=(0, 90, 220))
            canvas.text((2, row["y0"] * scale), f"r{i}", fill=(0, 90, 220), font=FONT)
    else:
        note += "  (no table geometry for this method)"
    for entry in PER_ROW.get(method, []):
        item = ITEMS[entry["n"]]
        if item["page"] == page["id"] and entry["truth"]:
            colour = (0, 160, 0) if entry.get("exact") else (230, 0, 0)
            canvas.rectangle([image.width - 9, item["top"] * scale, image.width - 2, item["bottom"] * scale], fill=colour)
            canvas.text((image.width - 34, item["y"] * scale - 6), f"#{entry['n']}", fill=colour, font=FONT)
    canvas.rectangle([0, 0, 8 + canvas.textlength(note, font=FONT), 15], fill=(255, 255, 200))
    canvas.text((4, 2), note, fill=(0, 0, 0), font=FONT)
    return image


def main():
    methods = sys.argv[1:] or [m for m in METHODS if (ROWS / m).exists()]
    for method in methods:
        out = common.OVERLAYS / method
        out.mkdir(parents=True, exist_ok=True)
        for page in PAGES:
            draw(method, page).save(out / f"{page['id']}.jpg", quality=72)
        print(method, len(PAGES), flush=True)
    done = [m for m in METHODS if (common.OVERLAYS / m).exists()]
    options = lambda values: "".join(f"<option>{v}</option>" for v in values)  # noqa: E731
    (common.OVERLAYS / "index.html").write_text(f"""<!doctype html><meta charset=utf-8><title>overlays</title>
<style>body{{font:14px sans-serif;margin:8px}}div{{display:flex;gap:8px}}figure{{margin:0;flex:1;min-width:0}}img{{width:100%}}</style>
page <select id=p>{options(p['id'] for p in PAGES)}</select>
left <select id=a>{options(done)}</select> right <select id=b>{options(done)}</select>
<div><figure><img id=ia></figure><figure><img id=ib></figure></div>
<script>function show(){{ia.src=a.value+'/'+p.value+'.jpg';ib.src=b.value+'/'+p.value+'.jpg'}}
a.value='pypdf_current';b.value='lines';p.value='f28p01';p.onchange=a.onchange=b.onchange=show;show()</script>""",
                                                 encoding="utf-8")


if __name__ == "__main__":
    main()
