"""Validator tests (فاز ۰): Excel formula errors, EVM totals vs the «جمع» row, negative amounts. No DB, no files."""

from decimal import Decimal

from app.features.volume_report.extraction.evm_parser import EvmRowData, ParsedEvm
from app.features.volume_report.extraction.validator import RawGrid, validate_evm_sheets, validate_grids


def test_formula_errors_are_aggregated_per_sheet_with_capped_cells():
    grids = [
        RawGrid(
            sheet_name="درآمد", probe_kind="income",
            rows=[["ok", "#REF!"], ["#DIV/0!", "fine"], ["#VALUE!", "#NAME?"], ["#N/A", "#NUM!"], ["#NULL!", "x"], ["#REF!", "y"]],
        ),
        RawGrid(sheet_name="هزینه", probe_kind="expense", rows=[["جمع", 120]]),
    ]
    warnings = validate_grids(grids)
    assert len(warnings) == 1
    assert warnings[0]["sheet"] == "درآمد"
    assert warnings[0]["sample"] == "#REF!"
    assert len(warnings[0]["cells"]) == 5  # capped so the warnings JSONB stays small


def test_clean_grids_produce_no_findings():
    grids = [RawGrid(sheet_name="درآمد", probe_kind="income", rows=[["شرح", 1200], ["جمع", 1200]])]
    assert validate_grids(grids) == []


def test_evm_column_sum_is_checked_against_the_declared_total_row():
    rows = [
        EvmRowData(row_no=2, project_name="چنگوله", is_total=False, pv=Decimal("100"), ev=Decimal("90"), ac=Decimal("95")),
        EvmRowData(row_no=3, project_name="راور", is_total=False, pv=Decimal("50"), ev=Decimal("45"), ac=Decimal("48")),
        EvmRowData(row_no=4, project_name=None, is_total=True, pv=Decimal("150"), ev=Decimal("135"), ac=Decimal("200")),
    ]
    warnings = validate_evm_sheets([ParsedEvm(sheet_name="EVM M", basis="actual", rows=rows)])
    mismatch = [w for w in warnings if w["code"] == "evm_total_mismatch"]
    assert [w["field"] for w in mismatch] == ["ac"]  # pv/ev sums match; ac (200 vs 143) diverges
    assert mismatch[0]["declared_total"] == "200" and mismatch[0]["rows_sum"] == "143"
    assert [w for w in warnings if w["code"] == "evm_negative_value"] == []


def test_small_rounding_stays_inside_the_tolerance():
    rows = [
        EvmRowData(row_no=2, project_name="چنگوله", is_total=False, pv=Decimal("100000000")),
        EvmRowData(row_no=3, project_name="راور", is_total=False, pv=Decimal("50000000")),
        EvmRowData(row_no=4, project_name=None, is_total=True, pv=Decimal("150490000")),  # ~0.33% off: rounding
    ]
    assert validate_evm_sheets([ParsedEvm(sheet_name="EVM", basis="actual", rows=rows)]) == []


def test_negative_amounts_are_flagged_aggregated_per_field():
    rows = [
        EvmRowData(row_no=2, project_name="الف", is_total=False, ac=Decimal("-5")),
        EvmRowData(row_no=3, project_name="ب", is_total=False, ac=Decimal("-1")),
        EvmRowData(row_no=4, project_name=None, is_total=True, ac=Decimal("-6")),
    ]
    warnings = validate_evm_sheets([ParsedEvm(sheet_name="EVM", basis="actual", rows=rows)])
    negative = [w for w in warnings if w["code"] == "evm_negative_value"]
    assert len(negative) == 1 and negative[0]["count"] == 2 and negative[0]["field"] == "ac"
    # the جمع row of summed negatives is consistent, so no mismatch finding
    assert [w for w in warnings if w["code"] == "evm_total_mismatch"] == []
