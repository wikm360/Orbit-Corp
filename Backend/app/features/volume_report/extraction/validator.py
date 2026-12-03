"""Pre-acceptance validation of a file (فاز ۰): Excel formula errors, negative EVM amounts, and the printed
«جمع» row vs the sum of the project rows.

Deterministic and read-only over what the extraction already holds; findings are warnings shaped like every other
extraction warning ({"code", "sheet", ...}) so they land on the file's `warnings` JSONB and the UI can show them
before anyone accepts the numbers. This never edits what the parsers read, and nothing here blocks a run — the
report flow (review / publish gate) decides what to do with the findings."""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

# Relative tolerance for sum-vs-total comparisons: the sheets print rounded amounts, so exact equality is never
# expected; a real discrepancy (گلومک's PV rows vs its declared total: ~7.6%) dwarfs it.
_TOTAL_TOLERANCE = Decimal("0.005")
_ABS_EPSILON = Decimal("1")

_EXCEL_ERROR_RE = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|NULL!|NUM!|N/A)")

# EVM money columns checked against the sheet's own «جمع» row (cpi/spi are ratios, never summed).
_EVM_SUM_FIELDS = ("contract_amount", "bcws", "pv", "ev", "ev_net", "ac")
_EVM_FIELD_LABELS = {
    "contract_amount": "مبلغ قرارداد", "bcws": "BCWS", "pv": "PV", "ev": "EV", "ev_net": "ev", "ac": "AC",
}


@dataclass(frozen=True)
class RawGrid:
    """JSON-safe grid of one sheet, captured for storage (`vr_raw_sheets`) and formula-error scanning."""

    sheet_name: str
    probe_kind: str
    rows: list[list[Any]] = field(default_factory=list)
    truncated: bool = False


def json_safe_cell(value: Any) -> Any:
    """One grid cell into a JSONB-safe value (openpyxl hands us datetimes and Decimals besides str/int/float)."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def validate_grids(grids: list[RawGrid]) -> list[dict[str, Any]]:
    """Formula-error scan over the raw grids: a workbook carrying #REF!/#DIV/0!/… is accepted only with the
    finding on record. One aggregated warning per sheet (cells capped) keeps the warnings JSONB small."""
    warnings: list[dict[str, Any]] = []
    for grid in grids:
        cells: list[str] = []
        sample: str | None = None
        for row_no, row in enumerate(grid.rows):
            for col_no, cell in enumerate(row):
                if isinstance(cell, str) and _EXCEL_ERROR_RE.search(cell):
                    if sample is None:
                        sample = cell[:40]
                    if len(cells) < 5:
                        cells.append(f"r{row_no + 1}c{col_no + 1}")
        if cells:
            warnings.append({"code": "excel_formula_error", "sheet": grid.sheet_name, "cells": cells, "sample": sample})
    return warnings


def validate_evm_sheets(evm_sheets: list[Any]) -> list[dict[str, Any]]:
    """Per EVM sheet: each money column's project-row sum vs the sheet's own «جمع» row, plus negative amounts
    (aggregated per sheet and field)."""
    warnings: list[dict[str, Any]] = []
    for evm in evm_sheets:
        totals = next((row for row in evm.rows if row.is_total), None)
        projects = [row for row in evm.rows if not row.is_total and row.project_name]
        if totals is not None and projects:
            for field_name in _EVM_SUM_FIELDS:
                declared = getattr(totals, field_name)
                if declared is None:
                    continue
                computed = sum(
                    (value for value in (getattr(row, field_name) for row in projects) if value is not None),
                    Decimal(0),
                )
                tolerance = max(_ABS_EPSILON, abs(declared) * _TOTAL_TOLERANCE)
                if abs(computed - declared) > tolerance:
                    warnings.append({
                        "code": "evm_total_mismatch", "sheet": evm.sheet_name, "field": field_name,
                        "label": _EVM_FIELD_LABELS[field_name],
                        "declared_total": str(declared), "rows_sum": str(computed),
                    })
        for field_name in ("pv", "ev", "ac", "contract_amount"):
            negatives = [row for row in projects if (value := getattr(row, field_name)) is not None and value < 0]
            if negatives:
                warnings.append({
                    "code": "evm_negative_value", "sheet": evm.sheet_name, "field": field_name,
                    "label": _EVM_FIELD_LABELS[field_name], "count": len(negatives),
                    "sample": {"project": negatives[0].project_name, "value": str(getattr(negatives[0], field_name))},
                })
    return warnings
