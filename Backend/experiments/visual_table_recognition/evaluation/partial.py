"""Score a model that was stopped early: only the pages it finished, next to the other methods on the SAME pages.

  python evaluation/partial.py tableformer_v1"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

from evaluation import methods, run_eval as ev  # noqa: E402

name = sys.argv[1]
done = {p.stem for p in (common.PRED / name).glob("f*.json")}
methods.PAGES = [p for p in methods.PAGES if p["id"] in done]
methods.MODELS = [name]
methods.run_models()

ev.PAGES = {k: v for k, v in ev.PAGES.items() if k in done}
ev.ITEMS = [i for i in ev.ITEMS if i["page"] in done]
lines_truth = ev.ruling_truth()
out = {}
for method in (name, f"hybrid_{name}", "pypdf_current", "lines", "cells_wireless", "tatr_all_band"):
    result, _ = ev.score(method, lines_truth)
    out[method] = result
    print(method, "gt=%d exact=%.1f%% chars_ok=%.1f%% incomplete=%d rowF1=%s median_s=%.2f" % (
        result["gt_rows"], 100 * result["exact"], 100 * result["chars_ok"], result["incomplete"],
        "%.1f%%" % (100 * result["row_f1"]) if "row_f1" in result else "-", result["median_s"] or 0))
common.save_json(common.REPORTS / f"partial_{name}.json", {"pages": len(done), "results": out})
print("pages", len(done))
