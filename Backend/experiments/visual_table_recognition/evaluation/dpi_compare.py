"""Render a subset of pages (those holding ground-truth rows) at other resolutions, re-run fast models on them, score.

  python evaluation/dpi_compare.py render        (main/eval env)
  VTR_MANIFEST=manifest_dpi200.json VTR_SUFFIX=@200 python adapters/<model>.py ...   (model env)
  python evaluation/dpi_compare.py score"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

SUBSET = 30
pages = common.manifest()
items = common.load_json(common.DATA / "annotation" / "items.json")
with_truth = sorted({i["page"] for i in items})[:SUBSET]

if sys.argv[1] == "render":
    import pypdfium2 as pdfium

    for dpi in (150, 200, 300):
        out = []
        for page in (p for p in pages if p["id"] in with_truth):
            name = f"images_dpi/{page['id']}@{dpi}.png"
            path = common.DATA / name
            path.parent.mkdir(parents=True, exist_ok=True)
            pdfium.PdfDocument(common.BACKEND / page["file"])[page["page"] - 1].render(scale=dpi / 72).to_pil().convert("RGB").save(path)
            out.append({**page, "image": name, "dpi": dpi})
        common.save_json(common.DATA / f"manifest_dpi{dpi}.json", out)
    print("rendered", len(with_truth), "pages at 150/200/300")
else:
    from evaluation import run_eval as ev
    from evaluation.methods import grid_rows, words_of

    lines_truth = ev.ruling_truth()
    results = {}
    for folder in sorted(common.PRED.glob("*@*")):
        saved, per_row, seconds = {}, [], []
        for pid in with_truth:
            pred = common.load_json(folder / f"{pid}.json")
            tables = [t for t in pred["tables"] if t["cells"]]
            rows, counts = grid_rows(tables[0] if tables else None, words_of({"id": pid}))
            saved[pid] = {"rows": rows, "assignment": counts}
            seconds.append(pred["seconds"])
        columns = {pid: ev.columns_of(d["rows"]) for pid, d in saved.items()}
        for item in items:
            truth = ev.TRUTH[item["n"]]
            if item["page"] in saved and truth:
                got = ev.read_row(folder.name, item, saved[item["page"]], columns[item["page"]])
                per_row.append(ev.metrics.compare(got["desc"] if got else None, truth))
        result = ev.structure(folder.name, saved, lines_truth)
        result.update(gt_rows=len(per_row), exact=sum(e["exact"] for e in per_row) / len(per_row),
                      median_s=sorted(seconds)[len(seconds) // 2])
        results[folder.name] = result
        print(folder.name, "exact %.1f%% rowF1 %.1f%% %.2fs" % (100 * result["exact"], 100 * result["row_f1"], result["median_s"]))
    common.save_json(common.REPORTS / "dpi.json", results)
