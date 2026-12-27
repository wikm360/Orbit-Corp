"""Microsoft Table Transformer (TATR). Env: tatr. Usage: table_transformer_adapter.py detect|structure [variant] [limit]

detect    -> predictions/detect/<page>.json   (table box used as the crop by every structure model)
structure -> predictions/tatr_<variant>/      variant: all | fin | all_band
Resize sizes follow the official src/inference.py (detection 800, structure 1000 on the longest side)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import base  # noqa: E402
import torch  # noqa: E402
from transformers import AutoImageProcessor, TableTransformerForObjectDetection  # noqa: E402

torch.set_num_threads(8)
CHECKPOINTS = {
    "detect": "microsoft/table-transformer-detection",
    "all": "microsoft/table-transformer-structure-recognition-v1.1-all",
    "fin": "microsoft/table-transformer-structure-recognition-v1.1-fin",
}


def load(name: str):
    processor = AutoImageProcessor.from_pretrained(CHECKPOINTS[name])
    model = TableTransformerForObjectDetection.from_pretrained(CHECKPOINTS[name]).eval()
    return processor, model


def infer(bundle, image, longest: int, threshold: float):
    processor, model = bundle
    scale = longest / max(image.size)
    resized = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))))
    inputs = processor(images=resized, do_resize=False, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)
    result = processor.post_process_object_detection(outputs, threshold=threshold, target_sizes=[(image.height, image.width)])[0]
    return [
        (model.config.id2label[int(label)], float(score), [float(v) for v in box])
        for label, score, box in zip(result["labels"], result["scores"], result["boxes"])
    ]


def structure(bundle, crop):
    found = infer(bundle, crop, 1000, 0.5)
    rows = [(b[1], b[3], s) for label, s, b in found if label == "table row"]
    cols = [(b[0], b[2], s) for label, s, b in found if label == "table column"]
    spans = [b for label, s, b in found if label in ("table spanning cell", "table projected row header")]
    return rows, cols, spans


def main(task: str, variant: str, limit: int | None):
    if task == "detect":
        out = base.PRED / "detect"
        out.mkdir(parents=True, exist_ok=True)

        def predict(bundle, page):
            image = base.image_of(page)
            boxes = [b for label, s, b in infer(bundle, image, 800, 0.5) if label.startswith("table")]
            box = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)] if boxes else None
            (out / f"{page['id']}.box").write_text(json.dumps({"bbox_px": box}))
            (out / f"{page['id']}.json").write_text(json.dumps({"bbox_px": box}))
            return []

        # base.run would overwrite <page>.json with the canonical form, so detection keeps its own meta folder.
        base.run("detect_meta", lambda: load("detect"), predict, limit)
        return

    band = variant.endswith("_band")
    checkpoint = variant.replace("_band", "")

    def predict(bundle, page):
        crop, ox, oy = base.table_crop(page)
        rows, cols, spans = [], [], []
        for strip, dy in (base.bands(crop) if band else [(crop, 0)]):
            r, c, s = structure(bundle, strip)
            rows += [(a + dy + oy, b + dy + oy, score) for a, b, score in r]
            cols += [(a + ox, b + ox, score) for a, b, score in c]
            spans += [[b[0] + ox, b[1] + dy + oy, b[2] + ox, b[3] + dy + oy] for b in s]
        bbox = [ox, oy, ox + crop.width, oy + crop.height]
        return [base.table_from_grid(bbox, base.dedupe(rows), base.dedupe(cols), spans)]

    base.run(f"tatr_{variant}", lambda: load(checkpoint), predict, limit)


if __name__ == "__main__":
    task = sys.argv[1]
    variant = sys.argv[2] if len(sys.argv) > 2 else "all"
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else None
    main(task, variant, limit)
