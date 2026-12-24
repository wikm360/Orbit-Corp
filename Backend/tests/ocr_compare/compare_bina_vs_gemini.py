#!/usr/bin/env python
"""Manual benchmark: Bina-0.4-Rizeh (local OCR) vs Gemini 3.5 Flash-Lite (API) on handwritten/printed Persian images.

This is NOT a pytest test (the file name does not start with ``test_``); run it by hand:

    python tests/ocr_compare/compare_bina_vs_gemini.py                       # default image: eval/dastkhat.jpeg
    python tests/ocr_compare/compare_bina_vs_gemini.py a.jpg b.png           # several images, both models read each
    python tests/ocr_compare/compare_bina_vs_gemini.py a.jpg --reference a=ref.txt   # also score CER/WER vs a reference

How the two models are run
- Bina-0.4-Rizeh is a *pipeline* (Surya layout + line detectors + CTC recognizers), not a VLM. It needs a pinned
  Python 3.12 + torch stack, so it runs in its own venv through its own CLI (`rizeh.py`) as a subprocess.
    BINA_DIR     default ~/models/Bina-0.4-Rizeh    (hf download Reza2kn/Bina-0.4-Rizeh --local-dir ...)
    BINA_PYTHON  default ~/models/bina-venv/bin/python
    BINA_DEVICE  default cpu (use cuda when a GPU exists)
- Gemini is called through the OpenAI-compatible gateway configured in `.env` (LLM_API_BASE_URL / LLM_API_KEY).
  The key is only read from the environment/.env and is never printed or written to the report.

Outputs go to eval/ocr_compare/<timestamp>/ : per-image raw texts (+ Bina json) and report.md / results.json.
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[2]
DEFAULT_IMAGE = BACKEND / "eval" / "dastkhat.jpeg"
OUT_ROOT = BACKEND / "eval" / "ocr_compare"

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_PROMPT = (
    "این تصویر یک نوشته‌ی فارسی (احتمالاً دست‌نویس) است. دقیقاً همه‌ی متن را همان‌طور که نوشته شده، خط به خط و به ترتیب "
    "خواندن استخراج کن. چیزی اضافه، خلاصه، ترجمه یا اصلاح نکن. اگر کلمه‌ای خوانا نیست به‌جای حدس زدن [نامفهوم] بنویس. "
    "فقط متن استخراج‌شده را بده، بدون هیچ توضیح یا markdown."
)


# --------------------------------------------------------------------------------------------- Bina (local)
def run_bina(image: Path, out_dir: Path) -> dict:
    bina_dir = Path(os.environ.get("BINA_DIR", Path.home() / "models" / "Bina-0.4-Rizeh"))
    python = os.environ.get("BINA_PYTHON", str(Path.home() / "models" / "bina-venv" / "bin" / "python"))
    device = os.environ.get("BINA_DEVICE", "cpu")
    if not (bina_dir / "rizeh.py").exists():
        return {"ok": False, "error": f"rizeh.py not found in {bina_dir} (set BINA_DIR)"}
    bina_out = out_dir / "bina_raw"
    t0 = time.perf_counter()
    proc = subprocess.run(
        [python, "rizeh.py", str(image), "--device", device, "--out", str(bina_out)],
        cwd=bina_dir, capture_output=True, text=True,
    )
    seconds = time.perf_counter() - t0  # includes model load (~5s on CPU), the CLI cannot separate it
    txt = bina_out / f"{image.stem}.txt"
    if proc.returncode != 0 or not txt.exists():
        return {"ok": False, "seconds": seconds, "error": (proc.stderr or proc.stdout)[-1500:]}
    meta = {}
    js = bina_out / f"{image.stem}.json"
    if js.exists():
        meta = json.loads(js.read_text(encoding="utf-8"))
    return {"ok": True, "seconds": seconds, "text": txt.read_text(encoding="utf-8").strip(), "meta": meta}


# -------------------------------------------------------------------------------------------- Gemini (API)
def run_gemini(image: Path) -> dict:
    env = {**dotenv_values(BACKEND / ".env"), **os.environ}
    base, key = env.get("LLM_API_BASE_URL"), env.get("LLM_API_KEY")
    if not base or not key:
        return {"ok": False, "error": "LLM_API_BASE_URL / LLM_API_KEY missing from .env"}
    mime = mimetypes.guess_type(image.name)[0] or "image/jpeg"
    data_url = f"data:{mime};base64,{base64.b64encode(image.read_bytes()).decode()}"
    payload = {
        "model": GEMINI_MODEL,
        "temperature": 0,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": GEMINI_PROMPT},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]}],
    }
    t0 = time.perf_counter()
    try:
        r = httpx.post(f"{base.rstrip('/')}/chat/completions", json=payload,
                       headers={"Authorization": f"Bearer {key}"}, timeout=180)
        seconds = time.perf_counter() - t0
        if r.status_code != 200:
            return {"ok": False, "seconds": seconds, "error": f"HTTP {r.status_code}: {r.text[:500]}"}
        body = r.json()
        text = (body["choices"][0]["message"].get("content") or "").strip()
        return {"ok": True, "seconds": seconds, "text": text, "usage": body.get("usage"),
                "finish_reason": body["choices"][0].get("finish_reason")}
    except Exception as exc:  # noqa: BLE001 - report any transport/parse failure instead of crashing the benchmark
        return {"ok": False, "seconds": time.perf_counter() - t0, "error": f"{type(exc).__name__}: {exc}"}


# --------------------------------------------------------------------------------------------- metrics
_ARABIC_TO_FA = str.maketrans({"ي": "ی", "ك": "ک", "ە": "ه", "ۀ": "ه"})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩0123456789", "۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹")


def normalize(text: str) -> str:
    """Light normalisation so the score reflects reading errors, not Unicode variants."""
    text = unicodedata.normalize("NFKC", text).translate(_ARABIC_TO_FA).translate(_DIGITS)
    text = re.sub(r"[\u064B-\u065F\u0670\u0640\u200c\u200d\u200e\u200f]", "", text)  # harakat, tatweel, ZWNJ/ZWJ/marks
    return re.sub(r"\s+", " ", text).strip()


def _edit_distance(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score(hyp: str, ref: str) -> dict:
    h, r = normalize(hyp), normalize(ref)
    cer = _edit_distance(list(r.replace(" ", "")), list(h.replace(" ", ""))) / max(1, len(r.replace(" ", "")))
    wer = _edit_distance(r.split(), h.split()) / max(1, len(r.split()))
    return {"cer_pct": round(100 * cer, 1), "wer_pct": round(100 * wer, 1)}


# ------------------------------------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="*", type=Path, default=[DEFAULT_IMAGE])
    ap.add_argument("--reference", action="append", default=[], metavar="STEM=FILE",
                    help="ground-truth text for an image (STEM is the image file name without extension)")
    ap.add_argument("--skip-bina", action="store_true")
    ap.add_argument("--skip-gemini", action="store_true")
    args = ap.parse_args()

    refs = {}
    for item in args.reference:
        stem, _, path = item.partition("=")
        refs[stem] = Path(path).read_text(encoding="utf-8")

    run_dir = OUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for image in args.images:
        image = image.resolve()
        print(f"\n=== {image.name} ===")
        entry = {"image": image.name, "models": {}}
        img_dir = run_dir / image.stem
        img_dir.mkdir(exist_ok=True)
        jobs = []
        if not args.skip_bina:
            jobs.append(("Bina-0.4-Rizeh (local, CPU)", lambda: run_bina(image, img_dir)))
        if not args.skip_gemini:
            jobs.append((GEMINI_MODEL + " (API)", lambda: run_gemini(image)))
        for name, fn in jobs:
            print(f"- running {name} ...", flush=True)
            res = fn()
            if res.get("ok"):
                (img_dir / (name.split()[0] + ".txt")).write_text(res["text"], encoding="utf-8")
                if image.stem in refs:
                    res["score"] = score(res["text"], refs[image.stem])
                print(f"  ok in {res['seconds']:.1f}s" + (f", {res['score']}" if "score" in res else ""))
            else:
                print(f"  FAILED: {res.get('error')}")
            entry["models"][name] = {k: v for k, v in res.items() if k != "meta"}
        results.append(entry)

    (run_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# Bina-0.4-Rizeh vs " + GEMINI_MODEL, ""]
    for e in results:
        md += [f"## {e['image']}", ""]
        for name, res in e["models"].items():
            head = f"### {name} — {res['seconds']:.1f}s" if "seconds" in res else f"### {name}"
            if "score" in res:
                head += f" — CER {res['score']['cer_pct']}% / WER {res['score']['wer_pct']}%"
            md += [head, "", "```text", res["text"] if res.get("ok") else f"FAILED: {res.get('error')}", "```", ""]
    (run_dir / "report.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nreport: {run_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
