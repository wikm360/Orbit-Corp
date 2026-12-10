"""Corpus coverage & parser benchmark tool for Orbit Analytics Suite (Phase 0 / Phase 1).

Runs the full deterministic extractor (`extract_file(..., with_analytics=True)`) on every Excel/PDF file under a
given directory (default: `eval/volume_report/1-25 Azar`) and reports exact coverage metrics:
- visible vs hidden sheets, parsed vs skipped
- EVM / income / line_prices / expense / machine / item / labor coverage
- known audit gaps (expense_layout_unknown, machines with active=None, section.total mismatch, hours > 168)

Usage:
    .venv/bin/python tools/vr_eval/audit_corpus.py [path/to/folder] [--json]
"""

import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.features.volume_report.extraction.normalize import Lexicon  # noqa: E402
from app.features.volume_report.extraction.runner import extract_file  # noqa: E402
from app.features.volume_report.extraction.workbook import open_workbook  # noqa: E402

_SUPPORTED_EXTS = {".xlsx", ".xlsm", ".xls", ".xlsb", ".pdf"}


def audit_directory(root: Path) -> dict:
    files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in _SUPPORTED_EXTS)
    totals = Counter()
    warning_counts = Counter()
    per_file: list[dict] = []

    for path in files:
        rel = str(path.relative_to(root))
        try:
            with open_workbook(str(path)) as wb:
                visible = sum(not s.is_hidden for s in wb.sheets)
                hidden = sum(s.is_hidden for s in wb.sheets)
            ex = extract_file(str(path), Lexicon([]), with_analytics=True, file_name=path.name)
            used_sheets = sum(1 for e in ex.sheet_log if e.get("used"))
            evm_rows = sum(len(e.rows) for e in ex.evm_sheets)
            income_lines = sum(len(s.lines) for s in ex.sheets)
            price_rows = sum(len(lp.rows) for lp in ex.line_prices)
            expense_sheets = len(ex.expenses)
            machines = 0
            machines_active_none = 0
            machines_idle_paid = 0
            expense_over_168h = 0
            expense_total_mismatch = 0
            subcontractor_rows = 0
            for exp in ex.expenses:
                m_sec = next((s for s in exp.sections if s.kind == "machine"), None)
                sub_sec = next((s for s in exp.sections if s.kind == "subcontractor"), None)
                if sub_sec:
                    subcontractor_rows += len(sub_sec.items)
                if m_sec and m_sec.machines:
                    machines += len(m_sec.machines)
                    machines_active_none += sum(1 for m in m_sec.machines if m.statuses.get("active") is None)
                    machines_idle_paid += sum(
                        1 for m in m_sec.machines
                        if (m.statuses.get("active") in (None, Decimal(0))) and (m.cost or Decimal(0)) > 0
                    )
                    max_h = max((m.hours for m in m_sec.machines if m.hours is not None), default=None)
                    if max_h is not None and max_h > Decimal(168):
                        expense_over_168h += 1
                    sum_cost = sum((m.cost for m in m_sec.machines if m.cost is not None), Decimal(0))
                    if m_sec.total is not None and abs(sum_cost - m_sec.total) > Decimal(1000):
                        expense_total_mismatch += 1
            for w in ex.warnings:
                warning_counts[w.get("code", "unknown")] += 1
            entry = {
                "file": rel, "visible_sheets": visible, "hidden_sheets": hidden, "used_sheets": used_sheets,
                "evm_sheets": len(ex.evm_sheets), "evm_rows": evm_rows,
                "income_sheets": len(ex.sheets), "income_lines": income_lines,
                "price_rows": price_rows, "expense_sheets": expense_sheets,
                "machines": machines, "machines_active_none": machines_active_none,
                "machines_idle_paid": machines_idle_paid, "subcontractor_rows": subcontractor_rows,
                "expense_over_168h": expense_over_168h, "expense_total_mismatch": expense_total_mismatch,
                "raw_sheets": len(ex.raw_sheets), "warnings": len(ex.warnings),
            }
            for k, v in entry.items():
                if isinstance(v, int):
                    totals[k] += v
            per_file.append(entry)
        except Exception as exc:  # noqa: BLE001
            totals["file_errors"] += 1
            per_file.append({"file": rel, "error": f"{type(exc).__name__}: {exc}"})

    vis = totals["visible_sheets"]
    totals["files"] = len(files)
    return {
        "corpus": str(root),
        "summary": {
            **dict(totals),
            "visible_sheet_coverage_pct": round((totals["used_sheets"] / vis * 100.0), 1) if vis else 0.0,
        },
        "warnings_by_code": dict(warning_counts.most_common()),
        "files": per_file,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit volume_report parser coverage on a real file corpus.")
    parser.add_argument("folder", nargs="?", default=str(BACKEND_ROOT / "eval/volume_report/1-25 Azar"))
    parser.add_argument("--json", action="store_true", help="Output full JSON report")
    args = parser.parse_args()
    report = audit_directory(Path(args.folder))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    s = report["summary"]
    print(f"Corpus: {report['corpus']}")
    print(f"Files: {s['files']} (errors: {s.get('file_errors', 0)})")
    print(f"Sheets: visible={s['visible_sheets']}, used={s['used_sheets']} ({s['visible_sheet_coverage_pct']}%), hidden={s['hidden_sheets']}, raw_archived={s['raw_sheets']}")
    print(f"EVM: {s['evm_sheets']} sheets / {s['evm_rows']} rows | Income: {s['income_sheets']} sheets / {s['income_lines']} lines | Prices: {s['price_rows']} rows")
    print(f"Expenses: {s['expense_sheets']} sheets | Machines: {s['machines']} (active=None: {s['machines_active_none']}, idle_but_paid: {s['machines_idle_paid']}) | Subcontractors: {s['subcontractor_rows']}")
    print(f"Anomalies: over_168h_sheets={s['expense_over_168h']}, machine_total_mismatch={s['expense_total_mismatch']}")
    print("Warnings by code:", report["warnings_by_code"])


if __name__ == "__main__":
    main()
