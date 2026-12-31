"""Drift guard: the finance P&L definition exists twice — in sql/rahkaran/41_finance_pnl.sql (what the chat reads) and as the
constants of budget_dashboard/service.py (what both dashboards compute with). They must never diverge, otherwise the chat and
the dashboards quote different profits. (The live numbers are compared by sql/rahkaran/examples/check_pnl_consistency.py.)"""

import importlib.util
import re
from pathlib import Path

from app.features.budget_dashboard import service as budget

ROOT = Path(__file__).resolve().parents[3]
SQL = (ROOT / "sql" / "rahkaran" / "41_finance_pnl.sql").read_text(encoding="utf-8")


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _codes_of(alias: str) -> set[str]:
    """GL codes inside `CASE WHEN LEFT(l.gl_code, 4) (= '..' | IN (..)) ... AS <alias>`."""
    match = re.search(r"SUM\(CASE WHEN LEFT\(l\.gl_code, 4\) (?:= '(\d{4})'|IN \(([^)]*)\)) THEN [^\n]*? AS " + alias + r"\b", SQL)
    assert match, alias
    return {match.group(1)} if match.group(1) else set(re.findall(r"\d{4}", match.group(2)))


def test_view_cost_codes_equal_the_dashboard_constants():
    assert _codes_of("operating_cost") == set(budget._OPERATING_COST_CODES)  # noqa: SLF001
    assert _codes_of("operating_revenue") == {"4110"}
    assert _codes_of("admin_expense") == {budget._ADMIN_CODE}  # noqa: SLF001
    assert _codes_of("financial_expense") == {budget._FINANCIAL_CODE}  # noqa: SLF001
    assert _codes_of("other_operating_revenue") == {"4113"} and _codes_of("non_operating_revenue") == {"4114"}
    assert _codes_of("other_operating_expense") == {budget._OTHER_OPERATING_COST_CODE}  # noqa: SLF001


def test_view_excludes_exactly_what_is_outside_the_formula():
    excluded = set(re.findall(r"\d{4}", re.search(r"NOT IN \(([^)]*)\)", SQL).group(1)))
    in_formula = {"4110", "4113", "4114", *budget._EXPENSE_CODES}  # noqa: SLF001
    assert excluded == in_formula


def test_view_uses_the_dashboard_document_filter():
    assert "is_valid_for_reports = 1" in SQL and "is_regular = 1" in SQL and "pnl_class IS NOT NULL" in SQL
    assert budget._BASE_FILTER == "is_valid_for_reports = 1 AND is_regular = 1 AND pnl_class IS NOT NULL"  # noqa: SLF001


def test_closed_year_cost_lives_on_5111():
    assert "5111" in budget._OPERATING_COST_CODES and "5111" in _codes_of("operating_cost")  # noqa: SLF001


def test_chat_knowledge_points_to_the_finance_views():
    notes = _load(ROOT / "sql" / "rahkaran" / "hints" / "notes.py", "dp_notes")
    for view in ("company_pnl_year", "project_pnl_year", "finance_pnl_month"):
        assert view in notes.VIEW_HINTS and view in notes.CORE_PROMPT
    assert "budget_performance" in notes.CORE_PROMPT and "5110" in notes.CORE_PROMPT
    # profit questions must not be steered to the wider estimate any more
    assert not {"سود", "زیان", "سود و زیان"} & set(notes.VIEW_HINTS["income_summary_year"]["keywords"])
    assert "profit_estimate" in notes.VIEW_HINTS["income_summary_year"]["pitfalls"]


def test_auto_applied_increments_are_re_applicable_view_files():
    """`ensure_layer.py` re-applies these files on a deploy: they must be pure CREATE OR ALTER VIEW (never tables/materialisation/drops)."""
    layer = _load(ROOT / "sql" / "rahkaran" / "ensure_layer.py", "dp_ensure_layer")
    files = [Path(p) for p in layer.increment_files() if p.endswith(".sql")]
    assert any(f.name.startswith("41_") for f in files)
    for file in files:
        text = file.read_text(encoding="utf-8").upper()
        assert "CREATE OR ALTER VIEW" in text
        for forbidden in ("CREATE TABLE", "DROP ", "INSERT ", "UPDATE ", "DELETE ", "SELECT INTO", " INTO #"):
            assert forbidden not in text, (file.name, forbidden)
    deployed = "".join(f.read_text(encoding="utf-8") for f in files)
    for view in ("workshop_survey_year", "payroll_by_cost_center_month", "payroll_by_department_month"):
        assert f"CREATE OR ALTER VIEW ai.{view} AS" in deployed, view
    first = layer.signature()
    assert first == layer.signature() and len(first) == 64
