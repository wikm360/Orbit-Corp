"""PaddleOCR table models. Env: paddle. Usage: slanet_adapter.py <variant> [limit]

variant: slanet_plus | slanet_plus_band            (structure tokens + one box per cell)
         cells_wired | cells_wireless              (RT-DETR-L cell detector; rows/columns are clustered from the boxes)"""

import os
import re
import statistics
import sys
from pathlib import Path

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
sys.path.insert(0, str(Path(__file__).parent))
import base  # noqa: E402
import numpy as np  # noqa: E402


def load_structure():
    from paddleocr import TableStructureRecognition

    return TableStructureRecognition(model_name="SLANet_plus", device="cpu", enable_mkldnn=False, cpu_threads=8)


def load_cells(kind: str):
    from paddleocr import TableCellsDetection

    return TableCellsDetection(model_name=f"RT-DETR-L_{kind}_table_cell_det", device="cpu", enable_mkldnn=False, cpu_threads=8)


def bgr(image):
    return np.asarray(image)[:, :, ::-1].copy()


def parse_structure(tokens: list[str], boxes) -> list[dict]:
    """HTML tokens + one 4-point box per <td> (in order) -> canonical cells with row/column indexes."""
    cells, occupied, row, col, index = [], set(), -1, 0, 0
    spans = {"rowspan": 1, "colspan": 1}
    open_cell = False

    def place():
        nonlocal col, index
        while (row, col) in occupied:
            col += 1
        if index < len(boxes):
            points = boxes[index]
            xs, ys = points[0::2], points[1::2]
            cells.append({"row_id": row, "column_id": col, "row_span": spans["rowspan"], "column_span": spans["colspan"],
                          "bbox": [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]})
        for r in range(spans["rowspan"]):
            for c in range(spans["colspan"]):
                occupied.add((row + r, col + c))
        col += spans["colspan"]
        index += 1

    for token in tokens:
        if token == "<tr>":
            row, col = row + 1, 0
        elif token == "<td></td>":
            spans = {"rowspan": 1, "colspan": 1}
            place()
        elif token.startswith("<td"):
            spans, open_cell = {"rowspan": 1, "colspan": 1}, True
        elif open_cell and (match := re.search(r'(rowspan|colspan)="(\d+)"', token)):
            spans[match.group(1)] = int(match.group(2))
        elif open_cell and token in (">", "</td>"):
            place()
            open_cell = False
    return cells


def structure_predict(band: bool):
    def predict(model, page):
        crop, ox, oy = base.table_crop(page)
        all_cells = []
        for strip, dy in (base.bands(crop) if band else [(crop, 0)]):
            result = model.predict(input=bgr(strip), batch_size=1)[0]
            cells = parse_structure(list(result["structure"]), [list(map(float, np.ravel(b))) for b in result["bbox"]])
            for cell in cells:
                x0, y0, x1, y1 = cell["bbox"]
                cell["bbox"] = [x0 + ox, y0 + dy + oy, x1 + ox, y1 + dy + oy]
            all_cells.append(cells)
        bbox = [ox, oy, ox + crop.width, oy + crop.height]
        if not band:
            return [base.table_from_cells(bbox, all_cells[0])]
        # bands: merge as row and column intervals
        parts = [base.table_from_cells(bbox, cells) for cells in all_cells if cells]
        rows = base.dedupe([(r["bbox"][1], r["bbox"][3], 1.0) for t in parts for r in t["rows"]])
        cols = base.dedupe([(c["bbox"][0], c["bbox"][2], 1.0) for t in parts for c in t["columns"]])
        return [base.table_from_grid(bbox, rows, cols)]

    return predict


def cluster(values: list[float], tolerance: float) -> list[list[float]]:
    groups: list[list[float]] = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= tolerance:
            groups[-1].append(value)
        else:
            groups.append([value])
    return groups


def cells_predict(model, page):
    crop, ox, oy = base.table_crop(page)
    result = model.predict(bgr(crop), threshold=0.3, batch_size=1)[0]
    boxes = [[float(v) for v in item["coordinate"]] for item in result["boxes"]]
    if not boxes:
        return [base.table_from_grid([ox, oy, ox + crop.width, oy + crop.height], [], [])]
    height = statistics.median(b[3] - b[1] for b in boxes)
    width = statistics.median(b[2] - b[0] for b in boxes)
    row_groups = cluster([(b[1] + b[3]) / 2 for b in boxes], height * 0.5)
    col_groups = cluster([(b[0] + b[2]) / 2 for b in boxes], width * 0.4)

    def which(groups, value):
        return min(range(len(groups)), key=lambda i: abs(statistics.mean(groups[i]) - value))

    cells = [{"row_id": which(row_groups, (b[1] + b[3]) / 2), "column_id": which(col_groups, (b[0] + b[2]) / 2),
              "row_span": 1, "column_span": 1, "bbox": [b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy]} for b in boxes]
    return [base.table_from_cells([ox, oy, ox + crop.width, oy + crop.height], cells)]


if __name__ == "__main__":
    variant = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if variant.startswith("slanet_plus"):
        base.run(variant, load_structure, structure_predict(variant.endswith("_band")), limit)
    else:
        base.run(variant, lambda: load_cells(variant.split("_")[1]), cells_predict, limit)
