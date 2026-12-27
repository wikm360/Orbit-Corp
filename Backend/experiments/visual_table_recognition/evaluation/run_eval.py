"""Score every method saved by methods.py. Writes outputs/reports/metrics.json, per_row.json and tables.md.

Two kinds of numbers, never mixed:
  * description / quantity metrics on 96 rows transcribed from page images (PROVISIONAL ground truth, read by an AI
    before any method output of this experiment was looked at; not verified by a human)
  * row-structure PROXY metrics on all pages, anchored on the unit word of each data row (no ground truth needed)"""

import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

import pypdfium2 as pdfium  # noqa: E402

from evaluation import anchors, metrics  # noqa: E402
from extractors import geometry  # noqa: E402

PAGES = {p["id"]: p for p in common.manifest()}
ROWS = common.PRED / "rows"
ANNOTATION = common.DATA / "annotation"
ITEMS = common.load_json(ANNOTATION / "items.json")
TRUTH = {int(line.split("\t")[0]): (line.split("\t", 1)[1] if "\t" in line else "")
         for line in (ANNOTATION / "ground_truth_provisional.tsv").read_text(encoding="utf-8").splitlines() if line}
ANCHORS = {pid: anchors.find(common.load_json(common.DATA / "text" / f"{pid}.json")["pymupdf"]) for pid in PAGES}
LINE_METHODS = {"pypdf_current", "pymupdf_current_logic"}


# ------------------------------------------------------------- which column is what (grid methods)
def is_unit(cell) -> bool:
    text = str(cell or "").strip()
    return bool(text) and len(text) < 22 and any(anchors.UNIT_WORD.match(t) for t in text.split()[:2])


def columns_of(rows: list[dict]) -> dict | None:
    """Content-based column roles, the same rule for every grid method. Grid columns are numbered right to left."""
    if not rows:
        return None
    width = max(len(r["cells"]) for r in rows)
    cell = lambda r, c: r["cells"][c] if c < len(r["cells"]) else None  # noqa: E731
    units = [sum(is_unit(cell(r, c)) for r in rows) for c in range(width)]
    if max(units, default=0) == 0:
        return None
    unit = units.index(max(units))
    data = [r for r in rows if is_unit(cell(r, unit))]
    numeric = lambda c: sum(bool(anchors.NUMBER.match(str(cell(r, c) or "").strip())) for r in data)  # noqa: E731
    qty = max((c for c in (unit - 1, unit - 2) if c >= 0 and numeric(c)), key=numeric, default=unit)  # many rows leave it blank
    letters = lambda c: sum(sum("آ" <= ch <= "ی" for ch in str(cell(r, c) or "")) for r in data)  # noqa: E731
    candidates = list(range(0, qty)) or [0]
    desc = max(candidates, key=letters)
    # these sheets print: unit, unit price, total (right to left)
    return {"desc": desc, "qty": qty, "unit": unit, "price": unit + 1, "total": unit + 2}


def cell_of(row, column):
    return row["cells"][column] if column is not None and column < len(row["cells"]) else None


def row_at(rows: list[dict], y: float) -> dict | None:
    holding = [r for r in rows if r["y0"] - 0.5 <= y <= r["y1"] + 0.5]
    if holding:
        return min(holding, key=lambda r: r["y1"] - r["y0"])
    near = [r for r in rows if min(abs(r["y0"] - y), abs(r["y1"] - y)) <= 3]
    return near[0] if near else None


# ------------------------------------------------------------- ground-truth rows
def read_row(method: str, item: dict, saved: dict, columns) -> dict | None:
    rows = saved["rows"]
    if method in LINE_METHODS:
        page_anchors = ANCHORS[item["page"]]
        wanted = item["qty"]
        if wanted is None:
            return None
        rank = sum(1 for a in page_anchors[: item["anchor"]] if a["qty"] == wanted)
        found = [l for l in rows if metrics.same_quantity(metrics.number(l["qty"]), wanted)]
        if rank >= len(found):
            return None
        return {"desc": found[rank]["desc"], "qty": metrics.number(found[rank]["qty"])}
    if columns is None:
        return None
    row = row_at(rows, item["y"])
    if row is None:
        return None
    q = str(cell_of(row, columns["qty"]) or "")
    return {"desc": cell_of(row, columns["desc"]), "qty": metrics.number(q),
            "price": metrics.number(cell_of(row, columns["price"])), "total": metrics.number(cell_of(row, columns["total"]))}


# ------------------------------------------------------------- structure proxies over all pages
def ruling_truth():
    out = {}
    documents = {}
    for pid, page in PAGES.items():
        if page["file"] not in documents:
            documents[page["file"]] = pdfium.PdfDocument(common.BACKEND / page["file"])
        vertical, horizontal = geometry.ruling_lines(documents[page["file"]][page["page"] - 1])
        edges = geometry.column_edges(vertical)
        if len(edges) < 3:
            continue
        span = edges[-1] - edges[0]
        ys = geometry.cluster([y for y, a, b in horizontal if b - a > 0.5 * span], 1.2)
        found = ANCHORS[pid]
        wanted = []
        for a, b in zip(found, found[1:]):
            between = [y for y in ys if a["y"] + 2 < y < b["y"] - 2]
            if between:
                wanted.append(min(between, key=lambda y: abs(y - (a["y"] + b["y"]) / 2)))
        if wanted:
            out[pid] = wanted
    return out


def structure(method: str, saved: dict[str, dict], lines_truth) -> dict:
    total = one = merged = missed = predicted = hit = wanted = 0
    status = Counter()
    for pid, data in saved.items():
        found = ANCHORS[pid]
        rows = data["rows"]
        status.update(data.get("assignment") or {})
        if not found:
            continue
        total += len(found)
        owners = []
        for a in found:
            holding = [i for i, r in enumerate(rows) if r["y0"] <= a["y"] <= r["y1"]]
            owners.append(min(holding, key=lambda i: rows[i]["y1"] - rows[i]["y0"]) if holding else None)
        count = Counter(o for o in owners if o is not None)
        for owner in owners:
            if owner is None:
                missed += 1
            elif count[owner] > 1:
                merged += 1
            else:
                one += 1
        lo, hi = found[0]["y"] - 4, found[-1]["y"] + 4
        predicted += sum(1 for r in rows if r["y1"] >= lo and r["y0"] <= hi and any(r["cells"]))
        edges = [v for r in rows for v in (r["y0"], r["y1"])]
        for y in lines_truth.get(pid, []):
            wanted += 1
            hit += any(abs(y - e) <= 3 for e in edges)
    precision, recall = one / max(1, predicted), one / max(1, total)
    cells = sum(status[k] for k in ("inside", "ambiguous", "unassigned"))
    return {
        "anchors": total, "row_precision": precision, "row_recall": recall,
        "row_f1": 2 * precision * recall / max(1e-9, precision + recall),
        "merged_rows": merged, "missed_rows": missed, "extra_rows": max(0, predicted - one - merged),
        "boundary_accuracy": hit / wanted if wanted else None,
        "words_inside": status["inside"] / cells if cells else None,
        "words_ambiguous": status["ambiguous"] / cells if cells else None,
        "words_unassigned": status["unassigned"] / cells if cells else None,
    }


def score(method: str, lines_truth) -> tuple[dict, list]:
    saved = {pid: common.load_json(ROWS / method / f"{pid}.json") if (ROWS / method / f"{pid}.json").exists()
             else {"rows": [], "seconds": 0, "failed": True} for pid in PAGES}
    columns = {} if method in LINE_METHODS else {pid: columns_of(d["rows"]) for pid, d in saved.items()}
    per_row = []
    for item in ITEMS:
        truth = TRUTH[item["n"]]
        got = read_row(method, item, saved[item["page"]], columns.get(item["page"]))
        entry = {"n": item["n"], "page": item["page"], "group": item["group"], "truth": truth,
                 "predicted": got["desc"] if got else None, "found": got is not None,
                 "qty_ok": bool(got) and metrics.same_quantity(got.get("qty"), item["qty"])}
        if truth:
            entry.update(metrics.compare(got["desc"] if got else None, truth))
        if got and got.get("price") is not None and got.get("total") is not None and got.get("qty") is not None:
            q, price, total = got["qty"], got["price"], got["total"]
            decimals = len(f"{q:.6f}".rstrip("0").split(".")[1])
            entry["money_ok"] = abs(q * price - total) <= price * 0.5 / 10**decimals + 2  # printed quantities are rounded
        per_row.append(entry)
    described = [e for e in per_row if e["truth"]]
    n = len(described)
    money = [e["money_ok"] for e in per_row if "money_ok" in e]
    group = lambda g: [e for e in described if e["group"] == g]  # noqa: E731
    seconds = [d["seconds"] for d in saved.values() if not d.get("failed")]
    result = {
        "gt_rows": n,
        "found": sum(e["found"] for e in described) / n,
        "exact": sum(e["exact"] for e in described) / n,
        "chars_ok": sum(e["chars_ok"] for e in described) / n,
        "incomplete": sum(e["incomplete"] for e in described),
        "extra_text": sum(e["extra_text"] and not e["empty"] for e in described),
        "cer": statistics.mean(e["cer"] for e in described),
        "wer": statistics.mean(e["wer"] for e in described),
        "missing_word_rate": sum(e["missing_words"] for e in described) / sum(e["words"] for e in described),
        "split_word_rate": sum(e["split_words"] for e in described) / sum(e["words"] for e in described),
        "qty_ok": sum(e["qty_ok"] for e in described) / n,
        "suspect_rows": len(group("suspect")), "suspect_exact": sum(e["exact"] for e in group("suspect")),
        "suspect_chars_ok": sum(e["chars_ok"] for e in group("suspect")),
        "random_rows": len(group("random")), "random_exact": sum(e["exact"] for e in group("random")),
        "money_checked": len(money), "money_ok": sum(money),
        "failed_pages": sum(bool(d.get("failed")) for d in saved.values()),
        "pages_without_columns": sum(1 for pid, c in columns.items() if c is None and ANCHORS[pid]),
        "median_s": statistics.median(seconds) if seconds else None,
    }
    if method not in LINE_METHODS:
        result.update(structure(method, saved, lines_truth))
    return result, per_row


def main():
    lines_truth = ruling_truth()
    methods = sorted(p.name for p in ROWS.iterdir() if p.is_dir())
    results, rows = {}, {}
    for method in methods:
        results[method], rows[method] = score(method, lines_truth)
    common.save_json(common.REPORTS / "metrics.json", results)
    common.save_json(common.REPORTS / "per_row.json", rows)

    def table(title, keys):
        out = [f"\n### {title}\n", "| method | " + " | ".join(k for k, _ in keys) + " |", "|" + "---|" * (len(keys) + 1)]
        for method in methods:
            values = []
            for _, spec in keys:
                key, kind = spec.split(":")
                v = results[method].get(key)
                values.append("-" if v is None else f"{v * 100:.1f}%" if kind == "p" else f"{v:.3f}" if kind == "f" else str(v))
            out.append(f"| {method} | " + " | ".join(values) + " |")
        return "\n".join(out)

    text = "\n".join([
        table("Description (provisional GT)", [("found", "found:p"), ("exact", "exact:p"), ("chars ok", "chars_ok:p"),
              ("incomplete", "incomplete:d"), ("extra text", "extra_text:d"), ("CER", "cer:f"), ("WER", "wer:f"),
              ("missing words", "missing_word_rate:p"), ("split words", "split_word_rate:p"), ("qty ok", "qty_ok:p"),
              ("suspect exact /26", "suspect_exact:d"), ("random exact /68", "random_exact:d")]),
        table("Rows and cells (proxy, all pages)", [("row P", "row_precision:p"), ("row R", "row_recall:p"), ("row F1", "row_f1:p"),
              ("merged", "merged_rows:d"), ("missed", "missed_rows:d"), ("extra", "extra_rows:d"),
              ("boundary acc", "boundary_accuracy:p"), ("words inside", "words_inside:p"), ("ambiguous", "words_ambiguous:p"),
              ("unassigned", "words_unassigned:p"), ("pages w/o columns", "pages_without_columns:d")]),
        table("Numbers and speed", [("qty×price=total ok", "money_ok:d"), ("checked", "money_checked:d"),
              ("failed pages", "failed_pages:d"), ("median s/page", "median_s:f")]),
    ])
    (common.REPORTS / "tables.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
