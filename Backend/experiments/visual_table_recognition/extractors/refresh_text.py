"""Re-extract only the PyMuPDF layer of the already prepared pages."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402
import pymupdf  # noqa: E402

from extractors import pdf_text  # noqa: E402

changed = 0
for page in common.manifest():
    path = common.DATA / "text" / f"{page['id']}.json"
    text = common.load_json(path)
    doc_page = pymupdf.open(common.BACKEND / page["file"])[page["page"] - 1]
    raw = pdf_text.pymupdf_words(doc_page, fix_ligatures=False)
    text["pymupdf"] = pdf_text.pymupdf_words(doc_page)
    changed += sum(a["text"] != b["text"] for a, b in zip(raw, text["pymupdf"]))
    common.save_json(path, text)
print("words with a lam-alef ligature put back in order:", changed)
