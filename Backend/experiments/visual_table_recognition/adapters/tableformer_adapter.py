"""IBM Docling TableFormer. Env: docling. Usage: tableformer_adapter.py <variant> [limit]

v1        TableFormer V1 "accurate", structure and predicted cell boxes only (do_matching=False)
v1_match  same, plus Docling's own linking of PDF text tokens to cells (do_matching=True) — how Docling joins the
          visual structure to the text layer; the matched text and boxes are what Docling would output
v2        TableFormerV2 (docling-project/TableFormerV2), OTSL + boxes, no matching
No OCR is run: the tokens are PyMuPDF words from the PDF text layer."""

import json
import sys
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import base  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402

torch.set_num_threads(8)


def load_v1():
    from docling_ibm_models.tableformer.data_management.tf_predictor import TFPredictor

    root = Path(snapshot_download("docling-project/docling-models", allow_patterns=["model_artifacts/tableformer/*"]))
    folder = root / "model_artifacts" / "tableformer" / "accurate"
    config = json.loads((folder / "tm_config.json").read_text())
    config["model"]["save_dir"] = str(folder)
    return TFPredictor(config, device="cpu", num_threads=8)


def predict_v1(matching: bool):
    def predict(model, page):
        image = base.image_of(page)
        box = base.detection_of(page) or [0, 0, image.width, image.height]
        scale = page["dpi"] / 72
        words = json.loads((base.DATA / "text" / f"{page['id']}.json").read_text(encoding="utf-8"))["pymupdf"]
        tokens = [{"id": i, "text": w["text"], "bbox": {"l": w["bbox"][0] * scale, "t": w["bbox"][1] * scale,
                                                       "r": w["bbox"][2] * scale, "b": w["bbox"][3] * scale}}
                  for i, w in enumerate(words)]
        page_input = {"width": image.width, "height": image.height, "image": np.asarray(image), "tokens": tokens if matching else []}
        output = model.multi_table_predict(page_input, [list(box)], do_matching=matching)[0]
        cells = []
        for item in output["tf_responses"]:
            b = item["bbox"]
            cells.append({
                "row_id": item["start_row_offset_idx"], "column_id": item["start_col_offset_idx"],
                "row_span": max(1, item["row_span"]), "column_span": max(1, item["col_span"]),
                "bbox": [b["l"], b["t"], b["r"], b["b"]],
                "model_text": " ".join(t["token"] for t in item.get("text_cell_bboxes", []) or []),
            })
        return [base.table_from_cells(box, cells)]

    return predict


def load_v2():
    from docling_ibm_models.tableformer_v2.model import TableFormerV2
    from torchvision import transforms as T
    from transformers import AutoTokenizer

    path = snapshot_download("docling-project/TableFormerV2")
    model = TableFormerV2.from_pretrained(path).eval()
    tokenizer = AutoTokenizer.from_pretrained(path)
    transform = T.Compose([T.Resize((448, 448)), T.ToTensor(), T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])])
    return model, tokenizer, transform


CELL_TAGS = {"fcel", "ecel", "ched", "rhed", "srow"}


def predict_v2(bundle, page):
    model, tokenizer, transform = bundle
    crop, ox, oy = base.table_crop(page)
    with torch.no_grad():
        output = model.generate(transform(crop).unsqueeze(0), tokenizer, max_length=2048)
    tags = []
    for token_id in output["generated_ids"][0].tolist():
        token = tokenizer.decode([token_id]).strip()
        if token in {"<pad>", "[UNK]", "<start>", "<end>"}:
            continue
        tags.append(token.strip("<>"))
    boxes = output["predicted_bboxes"]
    boxes = boxes[0][boxes[0].sum(dim=-1) > 0].tolist() if boxes is not None else []
    grid = [list(group) for is_break, group in groupby(tags, lambda t: t == "nl") if not is_break]
    cells, index = [], 0
    for r, row in enumerate(grid):
        for c, tag in enumerate(row):
            if tag not in CELL_TAGS:
                continue
            width = 1
            while c + width < len(row) and row[c + width] == "lcel":
                width += 1
            height = 1
            while r + height < len(grid) and c < len(grid[r + height]) and grid[r + height][c] == "ucel":
                height += 1
            if index < len(boxes):
                x0, y0, x1, y1 = boxes[index]
                cells.append({"row_id": r, "column_id": c, "row_span": height, "column_span": width,
                              "bbox": [ox + x0 * crop.width, oy + y0 * crop.height, ox + x1 * crop.width, oy + y1 * crop.height]})
            index += 1
    table = base.table_from_cells([ox, oy, ox + crop.width, oy + crop.height], cells)
    table["otsl_rows"], table["otsl_tags"] = len(grid), len(tags)
    return [table]


if __name__ == "__main__":
    variant = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if variant == "v2":
        base.run("tableformer_v2", load_v2, predict_v2, limit)
    else:
        base.run(f"tableformer_{variant}", load_v1, predict_v1(variant == "v1_match"), limit)
