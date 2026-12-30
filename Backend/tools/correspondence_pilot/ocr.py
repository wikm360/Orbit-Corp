"""OCR of the pages that have no usable text, incoming scans first. Results are cached, so re-running costs nothing."""

import base64
import hashlib
import io
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import api
from common import OUT, ROOT, load, save

sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from app.features.documents.ingestion.ocr import SYSTEM_OCR_PROMPT  # noqa: E402

MAX_PAGES_PER_ATTACHMENT = 8  # long appendices are read only up to here in the pilot
CACHE = OUT / "ocr_cache.json"


def page_image(page: dict) -> Image.Image:
    if "image" in page:
        return Image.open(OUT / page["image"]).convert("RGB")
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["pdftoppm", "-f", str(page["page"]), "-l", str(page["page"]), "-r", "150", "-png", "-singlefile",
                        str(OUT / page["pdf"]), f"{folder}/p"], check=True, capture_output=True, timeout=120)
        return Image.open(f"{folder}/p.png").convert("RGB")


def read_page(page: dict, cache: dict) -> None:
    try:
        image = page_image(page)
        if image.convert("L").resize((64, 64)).getextrema()[0] > 235:  # blank page: nothing to pay for
            page["text"] = ""
            return
        image.thumbnail((1600, 1600))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=85)
        key = hashlib.sha256(buffer.getvalue()).hexdigest()
        if key not in cache:
            url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
            cache[key] = api.chat("ocr", [{"type": "text", "text": SYSTEM_OCR_PROMPT},
                                          {"type": "image_url", "image_url": {"url": url, "detail": "high"}}],
                                  max_tokens=2500, est_in=5000)
        page["text"], page["ocr"] = cache[key], True
    except api.BudgetExceeded:
        page["skipped"] = "budget"
    except Exception as exc:  # noqa: BLE001
        page["error"] = f"{type(exc).__name__}: {exc}"[:200]


def main(limit: int | None) -> None:
    docs = load("docs.json")
    cache = load("ocr_cache.json") if CACHE.exists() else {}
    todo = []
    for doc in sorted(docs, key=lambda d: (d["kind"] != 5, d["file_id"])):
        todo += [p for p in doc["pages"] if ("image" in p or "pdf" in p) and p["page"] <= MAX_PAGES_PER_ATTACHMENT]
    todo = todo[:limit]
    print("pages to read", len(todo))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda p: read_page(p, cache), todo))
    save("ocr_cache.json", cache)
    save("docs.json", docs)
    print("read", sum(1 for p in todo if p.get("ocr")), "errors", sum("error" in p for p in todo),
          "skipped", sum("skipped" in p for p in todo), f"spent {api.spent():.4f} USD")


main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
