"""Build the evaluation set: the income pages the CURRENT production pipeline selects in the unique PDFs under eval/.
Writes outputs/data/manifest.json, one rendered PNG per page, and the three text layers (PyMuPDF words, pdfium words,
pypdf visitor chunks) plus the production baseline (method A) lines. Read-only on eval/."""

import hashlib
import logging
import re
import sys
import time

logging.disable(logging.CRITICAL)
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import common  # noqa: E402
import pymupdf  # noqa: E402
import pypdf  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from extractors import pdf_text  # noqa: E402

from app.features.volume_report.extraction.normalize import Lexicon  # noqa: E402
from app.features.volume_report.extraction.runner import extract_file  # noqa: E402

SKIP = ("نشریه", "ضابطه", "773.pdf", "101.pdf", "101_fixed", "10.pdf", "benchmark", "accountant", "CHGL")


def unique_files():
    base = common.BACKEND / "eval"
    files = sorted(base.glob("volume_report/**/*.pdf")) + sorted(base.glob("*.pdf")) + sorted(base.glob("Navid/*.pdf"))
    seen, keep = set(), []
    for f in files:
        if any(f.name.startswith(k) or (k in ("benchmark", "accountant", "CHGL") and k in f.name) for k in SKIP):
            continue
        digest = hashlib.md5(f.read_bytes()).hexdigest()
        if digest not in seen:
            seen.add(digest)
            keep.append(f)
    return keep


def main():
    lex = Lexicon.from_seed()
    pages = []
    for fi, path in enumerate(unique_files()):
        rel = str(path.relative_to(common.BACKEND))
        try:
            result = extract_file(str(path), lex)
        except Exception as exc:  # recorded, never fatal
            print("FAIL", rel, type(exc).__name__, exc)
            continue
        doc_mu, doc_pm = pymupdf.open(path), pdfium.PdfDocument(path)
        reader = pypdf.PdfReader(path)
        for sheet in result.sheets:
            if sheet.status != "ok":
                continue
            n = int(re.search(r"\(صفحه (\d+)\)", sheet.sheet_name).group(1))
            pid = f"f{fi:02d}p{n:02d}"
            t0 = time.perf_counter()
            image = doc_pm[n - 1].render(scale=common.DPI / 72).to_pil().convert("RGB")
            render_s = time.perf_counter() - t0
            (common.DATA / "images").mkdir(parents=True, exist_ok=True)
            image.save(common.DATA / "images" / f"{pid}.png")
            # table crop used by the structure models: the box of everything that is not white
            content = image.convert("L").point(lambda v: 255 if v < 245 else 0).getbbox()
            common.save_json(common.PRED / "detect" / f"{pid}.json",
                             {"bbox_px": list(content or (0, 0, image.width, image.height)), "source": "content"})
            text = {
                "pymupdf": pdf_text.pymupdf_words(doc_mu[n - 1]),
                "pdfium": pdf_text.pdfium_words(doc_pm[n - 1]),
                "pypdf": pdf_text.pypdf_chunks(reader.pages[n - 1]),
            }
            common.save_json(common.DATA / "text" / f"{pid}.json", text)
            baseline = [
                {"desc": l.description_raw, "qty": str(l.quantity), "unit_raw": l.unit_raw, "unit": l.unit_norm}
                for l in sheet.lines
            ]
            common.save_json(common.DATA / "baseline_a" / f"{pid}.json", baseline)
            pages.append({
                "id": pid, "file": rel, "page": n, "sheet": sheet.sheet_name, "basis": sheet.basis,
                "width_pt": image.width * 72 / common.DPI, "height_pt": image.height * 72 / common.DPI,
                "rotation": doc_mu[n - 1].rotation, "image": f"images/{pid}.png", "dpi": common.DPI,
                "render_s": round(render_s, 3),
            })
    common.save_json(common.DATA / "manifest.json", pages)
    print("files", len(unique_files()), "income pages", len(pages))


if __name__ == "__main__":
    main()
