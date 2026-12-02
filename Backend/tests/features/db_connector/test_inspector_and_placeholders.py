"""Phase-3 tests: stored result rows (model + service), deterministic inspection, and the answer placeholder
filter / number guard in the agent engine. No SQL Server, no LLM."""

import sys
import uuid

sys.path.insert(0, "sql/rahkaran")  # noqa: E402  (parser tests share the module path style)

import pytest

from app.features.agent.engine import PlaceholderFilter, _scan_unverified_numbers
from app.features.db_connector.artifacts import build_sql_result_artifact
from app.features.db_connector.inspector import page_rows, page_text, profile_text, value_counts_text


# ---------------------------------------------------------------- inspector -----------------------------------------------

COLUMNS = ["policy_no", "insurer", "vehicle", "premium_amount"]
ROWS = [
    ["p1", "بیمه نوین", "وانت مزدا", 103_584_002],
    ["p2", "بیمه نوین", "پژو 405", 61_534_119],
    ["p3", "بیمه ایران", "کامیون کمپرسی", 180_533_392],
    [None, "بیمه ایران", None, 0],
]


def test_profile_text_covers_all_rows_and_money_sums():
    text = profile_text(COLUMNS, ROWS, total_rows=None)
    assert "4" in text.split("بر همهٔ")[1][:10]  # 4 rows stated
    assert "345,651,513" in text  # premium sum: 103584002+61534119+180533392+0
    assert "تهی | متمایز" in text
    assert "نمونهٔ ابتدای نتیجه" in text
    assert "p1" in text and "p3" in text


def test_value_counts_counts_and_ties():
    text = value_counts_text(COLUMNS, ROWS, "insurer")
    assert "بیمه نوین | 2" in text
    assert "بیمه ایران | 2" in text
    assert "ستون «unknown» در این نتیجه وجود ندارد" in value_counts_text(COLUMNS, ROWS, "unknown")


def test_page_text_filter_and_paging():
    text, matched = page_text(COLUMNS, ROWS, 0, 2, "insurer", "نوین")
    assert matched == 2 and "p1" in text and "p2" in text and "p3" not in text
    text2, _ = page_text(COLUMNS, ROWS, 1, 2, None, None)  # rows 2-3 of 4: a continuation hint follows
    assert "p3" in text2 and "offset=3" in text2
    text3, matched3 = page_text(COLUMNS, ROWS, 0, 5, "missing_col", "x")
    assert matched3 == 0 and "وجود ندارد" in text3


def test_page_rows_json_shape():
    rows, total = page_rows(COLUMNS, ROWS, 1, 2)
    assert total == 4 and len(rows) == 2
    assert rows[0]["policy_no"] == "p2" and rows[0]["premium_amount"] == 61_534_119


# ---------------------------------------------------------------- artifact sums -------------------------------------------

def test_artifact_carries_column_sums():
    artifact = build_sql_result_artifact(
        query_id="q", question="؟", sql="SELECT 1", columns=["amount"], rows=[[5]], truncated=False,
        duration_ms=1, data_as_of={}, max_rows=10, column_sums={"amount": 12345},
    )
    assert artifact["column_sums"] == {"amount": 12345}
    assert artifact["result_id"] == artifact["query_id"]


# ---------------------------------------------------------------- placeholder filter --------------------------------------

ALIASES = {
    "r1": {"row_count": 1260, "column_sums": {"premium_total": 67_301_397_588}},
    "r2": {"row_count": 8, "column_sums": {}},
}


def test_placeholder_resolves_row_count_and_sum():
    ph = PlaceholderFilter(ALIASES)
    assert ph.feed("تعداد {{r1.row_count}} مورد و جمع {{r1.sum.premium_total}} ریال") + ph.finish() == \
        "تعداد 1,260 مورد و جمع 67,301,397,588 ریال"


def test_placeholder_split_across_chunks():
    ph = PlaceholderFilter(ALIASES)
    out = ph.feed("مجموعاً {{r2.") + ph.feed("row_count}} فقره") + ph.finish()
    assert out == "مجموعاً 8 فقره"


def test_placeholder_unknown_id_and_column_pass_through():
    ph = PlaceholderFilter(ALIASES)
    text = "{{r9.row_count}} و {{r1.sum.missing_col}}"
    assert ph.feed(text) + ph.finish() == text


# ---------------------------------------------------------------- number guard ---------------------------------------------

ARTIFACTS = [{"type": "sql_result", "rows": [["39,755,117"]], "row_count": 1260, "column_sums": {"s": 67301397588}}]


def test_guard_passes_numbers_from_tool_output_and_conversions():
    text = "جمعاً 67,301,397,588 ریال (۶٬۷۳۰٬۱۳۹٬۷۵۹ تومان) برای 1,260 ردیف در سال 1404."
    assert _scan_unverified_numbers(text, ARTIFACTS) == []


def test_guard_flags_fabricated_numbers():
    text = "تعداد 1,259 ردیف بود."  # 1259 vs the real 1260
    suspects = _scan_unverified_numbers(text, ARTIFACTS)
    assert suspects == ["1,259"]


def test_guard_ignores_years_and_short_numbers():
    assert _scan_unverified_numbers("سال 1404 تا 1405 برای 99 مورد", ARTIFACTS) == []
    assert _scan_unverified_numbers("", ARTIFACTS) == []


# ---------------------------------------------------------------- registry --------------------------------------------------

@pytest.mark.asyncio
async def test_inspect_tool_registered(monkeypatch):
    from app.features.agent.tools.registry import build_default_registry
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    names = [t.name for t in build_default_registry()._tools.values()]
    assert "inspect_accounting_result" in names
    monkeypatch.setattr(settings, "rahkaran_db_enabled", False)
    assert "inspect_accounting_result" not in [t.name for t in build_default_registry()._tools.values()]
