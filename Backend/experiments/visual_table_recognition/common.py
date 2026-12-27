"""Shared paths and helpers. Canonical geometry space everywhere: the DISPLAYED page (rotation applied), origin top-left,
unit = PDF point. Model adapters work in image pixels and convert with scale = dpi / 72."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent
OUT = HERE / "outputs"
DATA = OUT / "data"
PRED = OUT / "predictions"
OVERLAYS = OUT / "overlays"
REPORTS = OUT / "reports"
CACHE = Path(os.environ.get("VTR_CACHE", Path.home() / ".cache" / "orbit-vtr"))
DPI = int(os.environ.get("VTR_DPI", "150"))

if str(BACKEND) not in sys.path:
    sys.path.append(str(BACKEND))


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def manifest():
    return load_json(DATA / "manifest.json")
