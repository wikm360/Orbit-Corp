"""Pick rows for ground truth (all previously-suspect rows + a random sample) and cut their image crops.
Writes outputs/data/annotation/{items.json, sheet_NN.png, annotation_template.csv}. No method output is read
except the page/quantity keys of the previous run's suspect rows."""

import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402
from evaluation import anchors  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

pages = common.manifest()
by_key = {(p["file"], p["page"]): p for p in pages}
rows = {}
for p in pages:
    words = common.load_json(common.DATA / "text" / f"{p['id']}.json")["pymupdf"]
    found = anchors.find(words)
    for i, a in enumerate(found):
        above = found[i - 1]["y"] if i else a["y"] - 30
        below = found[i + 1]["y"] if i + 1 < len(found) else a["y"] + 30
        rows[(p["id"], i)] = {"page": p["id"], "anchor": i, "y": a["y"], "qty": a["qty"], "unit_x": a["unit_x"],
                              "top": max((above + a["y"]) / 2, a["y"] - 22), "bottom": min((below + a["y"]) / 2, a["y"] + 22)}

suspect, seen = [], set()
for f in sorted((common.OUT / "baseline" / "previous_flow_results").glob("*.json")):
    data = common.load_json(f)
    for pg in data["pages"]:
        for r in pg["rows"]:
            if not r["status"].startswith("suspect"):
                continue
            x = r["a"] or r["b"]
            page = by_key.get((data["file"], pg["page"]))
            key = (r["a"] and r["a"]["desc"], r["b"] and r["b"]["desc"])
            if page is None or key in seen:
                continue
            quantities = [float(v["q"]) for v in (r["b"], r["a"]) if v]
            match = [k for k, row in rows.items() if k[0] == page["id"] and row["qty"] is not None
                     and any(abs(row["qty"] - q) < 1e-3 for q in quantities)]
            if match:
                seen.add(key)
                suspect.append(match[0])
suspect = list(dict.fromkeys(suspect))
nonzero = [k for k, row in rows.items() if row["qty"] and k not in suspect]
random.seed(20261227)
random.shuffle(nonzero)
chosen = [(k, "suspect") for k in suspect] + [(k, "random") for k in nonzero[:70]]
random.shuffle(chosen)

out = common.DATA / "annotation"
out.mkdir(parents=True, exist_ok=True)
items, crops = [], []
for n, (key, group) in enumerate(chosen, 1):
    row = rows[key]
    page = next(p for p in pages if p["id"] == row["page"])
    scale = page["dpi"] / 72
    image = Image.open(common.DATA / page["image"]).convert("RGB")
    crop = image.crop((int((row["unit_x"] - 60) * scale), int(row["top"] * scale) - 2, image.width, int(row["bottom"] * scale) + 2))
    content = crop.convert("L").point(lambda v: 255 if v < 215 else 0).getbbox()
    if content:
        crop = crop.crop((0, 0, min(crop.width, content[2] + 4), crop.height))
    zoom = 2.0 if crop.width < 700 else 1.4
    crops.append(crop.resize((int(crop.width * zoom), int(crop.height * zoom)), Image.LANCZOS))
    items.append({"n": n, "group": group, **row})
for part in range(0, len(crops), 16):
    block = crops[part:part + 16]
    width = max(c.width for c in block) + 60
    sheet = Image.new("RGB", (width, sum(c.height + 8 for c in block)), "white")
    draw, y = ImageDraw.Draw(sheet), 0
    for j, crop in enumerate(block):
        sheet.paste(crop, (60, y))
        draw.text((6, y + crop.height // 2 - 6), f"#{part + j + 1}", fill="red")
        draw.line((0, y + crop.height + 3, width, y + crop.height + 3), fill="red", width=2)
        y += crop.height + 8
    sheet.save(out / f"sheet_{part // 16 + 1:02d}.png")
(out / "items.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
with open(out / "annotation_template.csv", "w", newline="", encoding="utf-8-sig") as fh:
    writer = csv.writer(fh)
    writer.writerow(["n", "page_id", "description_true", "unit_true", "quantity_true", "checked_by"])
    for it in items:
        writer.writerow([it["n"], it["page"], "", "", "", ""])
print("rows with anchors", len(rows), "pages without anchors", sum(1 for p in pages if not any(k[0] == p["id"] for k in rows)),
      "suspect", len(suspect), "items", len(items), "sheets", (len(items) + 15) // 16)
