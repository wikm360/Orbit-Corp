"""File-level extraction: probe every sheet, parse the income ones, build the `sheet_log` stored on `vr_report_files`."""

import os
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.features.volume_report.extraction.continuation import continuation_grid
from app.features.volume_report.extraction.evm_parser import ParsedEvm, parse_evm_sheet
from app.features.volume_report.extraction.expense import ParsedExpense, parse_expense_sheet
from app.features.volume_report.extraction.income_totals import IncomeTotals, detect_basis, parse_income_totals

from app.features.volume_report.extraction.income_parser import ParsedSheet, parse_income_sheet
from app.features.volume_report.extraction.line_prices import ParsedLinePrices, parse_line_prices
from app.features.volume_report.extraction.normalize import Lexicon
from app.features.volume_report.extraction.pdf_table_reader import rejection_reason
from app.features.volume_report.extraction.pv_plan import ParsedPvPlan, parse_pv_plan
from app.features.volume_report.extraction.period_range import PeriodRange, find_period_range
from app.features.volume_report.extraction.probe import SheetProbe, probe_workbook, suggest_company
from app.features.volume_report.extraction.validator import RawGrid, json_safe_cell, validate_evm_sheets, validate_grids
from app.features.volume_report.extraction.workbook import Rows, SheetData, open_workbook

# Caps of the raw-sheet archive (`vr_raw_sheets`): the workbook reader already limits sheets to about this size;
# anything beyond is flagged `truncated` instead of silently dropped.
_RAW_MAX_ROWS = 400
_RAW_MAX_COLS = 60


@dataclass
class FileExtraction:
    sheet_log: list[dict[str, Any]] = field(default_factory=list)
    sheets: list[ParsedSheet] = field(default_factory=list)
    evm_sheets: list[ParsedEvm] = field(default_factory=list)
    income_totals: list[tuple[str, str, IncomeTotals]] = field(default_factory=list)  # (sheet, basis, totals)
    pv_plan: ParsedPvPlan | None = None
    suggested_company: str | None = None
    title_period: PeriodRange | None = None  # the period most of the sheet titles name (a forecast file's own period), if any
    warnings: list[dict[str, Any]] = field(default_factory=list)
    # Opt-in analytics passes (settings.vr_analytics_enabled): never filled by the default quantity pipeline.
    expenses: list[ParsedExpense] = field(default_factory=list)
    line_prices: list[ParsedLinePrices] = field(default_factory=list)
    # Raw grids of every sheet (with_analytics only): stored on vr_raw_sheets so future parsers can read this
    # file again without re-uploading it. Only filled when `with_analytics` is set.
    raw_sheets: list[RawGrid] = field(default_factory=list)


def _log_entry(probe: SheetProbe, parsed: ParsedSheet | None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "sheet": probe.sheet,
        "visibility": probe.visibility,
        "kind": probe.kind,
        "used": probe.used,
        "reason": probe.reason,
    }
    if parsed is not None:
        entry.update(
            used=parsed.status == "ok",
            reason=None if parsed.status == "ok" else parsed.status,
            basis=parsed.basis,
            site_name=parsed.site_name,
            rows_total=parsed.rows_total,
            rows_nonzero=parsed.rows_nonzero,
            rows_nonphysical=parsed.rows_nonphysical,
            header_row=parsed.header_row,
            columns=parsed.columns,
        )
        if parsed.status == "layout_unknown":
            entry["layout_unknown"] = True
    return entry


def _unreadable(rows: list[list[Any]]) -> bool:
    text = "".join(str(c) for row in rows for c in row if c is not None)
    controls = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\t\r")
    return len(text) >= 20 and controls / len(text) > 0.15


def _prefer_table_reading(sheet: SheetData, parsed: ParsedSheet, lexicon: Lexicon) -> tuple[ParsedSheet, Rows, str | None]:
    """(sheet to use, the grid its row numbers refer to, why the table reading of a PDF page was not used). Site name, basis
    and the period check stay those of the first reading: the table grid holds the table only, not the page titles."""
    grid = sheet.table_rows()
    if grid is None:
        return parsed, sheet.rows(), "no_table"
    table = parse_income_sheet(sheet.name, grid, lexicon, None, None, parsed.basis)
    reason = rejection_reason(parsed, table)
    if reason is not None:
        return parsed, sheet.rows(), reason
    table.site_name, table.site_name_norm, table.site_kind_guess = parsed.site_name, parsed.site_name_norm, parsed.site_kind_guess
    table.warnings += [w for w in parsed.warnings if w["code"] == "period_label_mismatch"]
    return table, grid, None


def extract_file(
    path: str, lexicon: Lexicon, period_label: str | None = None, layout_overrides: dict[str, dict] | None = None,
    force_planned: bool = False,
    pv_only: bool = False,
    evm_only: bool = False,
    file_name: str | None = None,
    with_analytics: bool = False,
) -> FileExtraction:
    """Blocking (file I/O): run in a worker/thread. `file_name` is the name the user gave the file: the stored path is `<uuid>.<ext>`,
    so without it a "پیش بینی" in the file name (the only hint of some forecasts) would never be seen.
    `with_analytics` turns on the opt-in expense / unit-price passes; off = exactly the pre-analytics behaviour."""
    display_name = file_name or os.path.basename(path)
    result = FileExtraction()
    last_income: ParsedSheet | None = None
    title_periods: Counter = Counter()
    table_reader = get_settings().vr_pdf_table_reader and path.lower().endswith(".pdf")
    with open_workbook(path) as workbook:
        probes = probe_workbook(workbook)
        result.suggested_company = suggest_company(workbook, probes)
        # Raw grids (cached rows, JSON-safe cells): input of the formula-error scan and, with analytics on,
        # of the vr_raw_sheets archive.
        grids = []
        for sheet, probe in zip(workbook.sheets, probes):
            rows = sheet.rows()
            grids.append(RawGrid(
                sheet_name=sheet.name,
                probe_kind=probe.kind,
                rows=[[json_safe_cell(cell) for cell in row[:_RAW_MAX_COLS]] for row in rows[:_RAW_MAX_ROWS]],
                truncated=len(rows) > _RAW_MAX_ROWS or any(len(r) > _RAW_MAX_COLS for r in rows),
            ))
        if with_analytics:
            result.raw_sheets = grids
        for sheet, probe in zip(workbook.sheets, probes):
            if not pv_only and not sheet.is_hidden:
                named = find_period_range(" ".join(str(c) for row in sheet.rows()[:6] for c in row if isinstance(c, str)))
                if named is not None:
                    title_periods[named] += 1
            if pv_only:
                # A monthly PV plan file: only its PV sheet is read (the company-wide EVM workbook has dozens of other sheets).
                plan = None if sheet.is_hidden else parse_pv_plan(sheet.name, sheet.rows())
                if plan is not None and result.pv_plan is None:
                    result.pv_plan = plan
                result.sheet_log.append({
                    "sheet": probe.sheet, "visibility": probe.visibility, "kind": "pv_plan" if plan is not None else "other",
                    "used": plan is not None, "reason": None if plan is not None else "not_pv_plan_sheet",
                    "pv_rows": len(plan.rows) if plan is not None else None, "basis": "planned",
                })
                continue
            evm = None if sheet.is_hidden else parse_evm_sheet(sheet.name, sheet.rows(), display_name, period_label)
            if evm is not None:
                # The EVM summary (PV/EV/AC/CPI/SPI per project) is its own data set, never an income table.
                if force_planned:
                    evm.basis = "planned"
                result.evm_sheets.append(evm)
                result.warnings.extend({**w, "sheet": sheet.name} for w in evm.warnings)
                result.sheet_log.append({
                    "sheet": probe.sheet, "visibility": probe.visibility, "kind": "evm", "used": True, "reason": None,
                    "basis": evm.basis, "evm_rows": len(evm.rows), "header_row": evm.header_row,
                })
                continue
            if not sheet.is_hidden:
                totals = parse_income_totals(sheet.rows())
                if totals is not None:
                    totals_basis = "planned" if force_planned else detect_basis(sheet.name, sheet.rows(), display_name, period_label)
                    result.income_totals.append((sheet.name, totals_basis, totals))
            if with_analytics and not sheet.is_hidden and not pv_only and not force_planned and probe.kind in ("expense", "other"):
                # Opt-in weekly cost sheets ("گزارش هزینه پروژه …"). A misspelled «هرینه …» name classifies as
                # "other", so content is the real test; a None here keeps the old sheet_log entry untouched.
                try:
                    expense = parse_expense_sheet(sheet.name, sheet.rows())
                except Exception:  # noqa: BLE001 - an unreadable expense sheet is a warning, never a failed report
                    expense = None
                    result.warnings.append({"code": "expense_parse_failed", "sheet": sheet.name})
                if expense is not None and (expense.sections or expense.totals):
                    result.expenses.append(expense)
                    result.warnings.extend({**w, "sheet": sheet.name} for w in expense.warnings)
                    result.sheet_log.append({
                        "sheet": probe.sheet, "visibility": probe.visibility, "kind": "expense", "used": True, "reason": None,
                        "site_name": expense.site_name,
                        "machines": len(next((s.machines for s in expense.sections if s.kind == "machine"), [])),
                        "sections": [s.kind for s in expense.sections],
                        "cost_month": str(expense.totals.get("month")) if expense.totals.get("month") is not None else None,
                    })
                    continue
                if expense is not None:
                    # Detected but unreadable: keep the ordinary unused entry, record why.
                    result.warnings.extend({**w, "sheet": sheet.name} for w in expense.warnings)
            if not sheet.is_hidden and probe.kind == "other" and _unreadable(sheet.rows()):
                # Broken font encoding: the PDF holds control characters instead of letters, nothing can be read from it.
                if not any(w.get("code") == "unreadable_pdf_font" for w in result.warnings):
                    result.warnings.append({"code": "unreadable_pdf_font"})
                result.sheet_log.append({"sheet": probe.sheet, "visibility": probe.visibility, "kind": "other", "used": False, "reason": "unreadable_font"})
                continue
            # A forecast file ("پیش بینی" in its name or title) keeps plain "درآمد …" sheet names: those are still the forecast.
            if evm_only:
                continue  # re-reading only the EVM / income-totals / PV-plan rows: no income lines, nothing for the classification
            basis = "planned" if force_planned or probe.kind == "planned" or detect_basis(sheet.name, sheet.rows(), display_name, period_label) == "planned" else "actual"
            override = (layout_overrides or {}).get(sheet.name)
            parsed = parse_income_sheet(sheet.name, sheet.rows(), lexicon, period_label, override, basis) if probe.used else None
            grid, reader, reader_reason = None, None, None
            # A confirmed layout names rows and columns of the first reading, so such a sheet stays on it.
            if parsed is not None and table_reader and not override:
                parsed, grid, reader_reason = _prefer_table_reading(sheet, parsed, lexicon)
                reader = "text" if reader_reason else "table"
            continuation = False
            if (parsed is None or parsed.status == "layout_unknown") and last_income is not None:
                # A headerless page that carries on the previous project's table (whatever its name says: "هزینه", "صفحه", …).
                carried = continuation_grid(sheet.rows())
                if carried is not None:
                    parsed = parse_income_sheet(sheet.name, carried, lexicon, None, None, last_income.basis)
                    grid, reader, reader_reason = None, "text" if table_reader else None, None
                    parsed.site_name, parsed.site_name_norm, parsed.site_kind_guess = last_income.site_name, last_income.site_name_norm, last_income.site_kind_guess
                    continuation = True
            if parsed is not None and parsed.status == "ok" and not continuation:
                last_income = parsed
            if with_analytics and parsed is not None and parsed.status == "ok" and not continuation:
                # Unit prices of the coefficient layout, keyed to the same (sheet, row_no) the quantities used.
                # Reading them again from the raw rows keeps the quantity pass completely untouched.
                try:
                    prices = parse_line_prices(sheet.name, grid if reader == "table" else sheet.rows())
                except Exception:  # noqa: BLE001 - prices are enrichment, they must not break the quantity pass
                    prices = None
                if prices is not None:
                    result.line_prices.append(prices)
            if parsed is not None and probe.kind == "planned" and parsed.status != "ok":
                # A forecast sheet we cannot read is never worth a layout question: the actuals do not depend on it.
                entry = _log_entry(probe, parsed)
                entry.update(used=False, reason="planned_layout_unknown")
                entry.pop("layout_unknown", None)
                result.sheet_log.append(entry)
                continue
            if parsed is not None:
                result.sheets.append(parsed)
                result.warnings.extend({**w, "sheet": sheet.name} for w in parsed.warnings)
            entry = _log_entry(probe, parsed)
            if parsed is not None and reader is not None:
                entry["reader"] = reader
                if reader_reason:
                    entry["reader_reason"] = reader_reason
            if continuation:
                entry.update(kind="planned" if parsed.basis == "planned" else "income", continuation=True)
            if probe.used and (layout_overrides or {}).get(sheet.name):
                entry["layout_override"] = layout_overrides[sheet.name]  # kept so a re-run applies the confirmed layout again
            result.sheet_log.append(entry)
    if title_periods:
        result.title_period = title_periods.most_common(1)[0][0]
    # Pre-acceptance findings (فاز ۰): formula errors and EVM totals/negatives — warnings only, never a failed run.
    result.warnings.extend(validate_grids(grids))
    result.warnings.extend(validate_evm_sheets(result.evm_sheets))
    return result


def suggest_kind_for_file(path: str) -> tuple[str, int | None]:
    """Cheap probe for the wizard (blocking): ("monthly_pv" | "monthly_plan" | "period", Jalali month or None)."""
    from app.features.volume_report.extraction.plan_month import detect_plan_month
    from app.features.volume_report.extraction.pv_plan import detect_pv_plan

    pv_plan = detect_pv_plan(path)
    if pv_plan is not None:
        return "monthly_pv", pv_plan.month
    month = detect_plan_month(path)
    return ("monthly_plan", month) if month else ("period", None)


def suggest_company_for_file(path: str) -> str | None:
    """Cheap probe for the wizard (blocking): only the summary-sheet company hint."""
    with open_workbook(path) as workbook:
        return suggest_company(workbook, probe_workbook(workbook))


def read_sheet_rows(path: str, sheet_name: str) -> list[list]:
    """Rows of one sheet (blocking). Callers must mask numeric cells before showing them to a model."""
    with open_workbook(path) as workbook:
        for sheet in workbook.sheets:
            if sheet.name == sheet_name:
                return sheet.rows()
    return []
