"""The second (table-cell) reading of PDF income pages, and the gate that decides whether it may replace the pypdf one."""

from decimal import Decimal
from pathlib import Path

import pymupdf
import pytest

from app.features.volume_report.extraction.income_parser import parse_income_sheet
from app.features.volume_report.extraction.normalize import Lexicon
from app.features.volume_report.extraction.pdf_table_reader import (
    build_grid,
    cell_text,
    fix_lam_alef,
    lam_alef_pairs,
    page_loader,
    rejection_reason,
)
from app.features.volume_report.extraction.runner import _prefer_table_reading, extract_file
from app.features.volume_report.extraction.workbook import SheetData
from app.features.volume_report.pipeline import carried_keys

LEX = Lexicon.from_seed()
HEADER = ["فعالیت", "حجم", "واحد"]


def _sheet(*rows):
    return parse_income_sheet("درآمد", [HEADER, *rows], LEX)


def _word(text, x0, x1, y0=10, y1=18, line=(0, 0), word=0):
    return {"text": text, "bbox": (x0, y0, x1, y1), "line": line, "word": word}


def test_lam_alef_ligature_is_swapped_but_a_real_alef_lam_is_not():
    char = lambda c, x0, x1: {"c": c, "bbox": (x0, 0, x1, 8)}  # noqa: E731
    ligature = lam_alef_pairs([char("ا", 10, 10), char("ل", 5, 10)])
    assert fix_lam_alef("الیه", (0, 0, 20, 8), ligature) == "لایه"
    real = lam_alef_pairs([char("ا", 12, 15), char("ل", 8, 12)])
    assert fix_lam_alef("کانال", (0, 0, 20, 8), real) == "کانال"
    both = lam_alef_pairs([char("ا", 40, 43), char("ل", 36, 40), char("ا", 20, 20), char("ل", 15, 20)])
    assert fix_lam_alef("الال", (10, 0, 50, 8), both) == "اللا"


def test_cell_text_keeps_word_order_and_never_joins_two_numbers():
    # MuPDF numbers the words of a line in reading order; "C16" sits left of "بتن" on the page and stays after it
    assert cell_text([_word("C16", 10, 25, word=1), _word("بتن", 30, 45, word=0)]) == "بتن C16"
    two_rows = [_word("75", 10, 20, 10, 18), _word("31", 10, 20, 24, 32, line=(0, 1))]
    assert cell_text(two_rows) == "75 / 31"


def test_grid_columns_run_right_to_left_and_merged_cells_keep_their_place():
    header = [(0, 0, 40, 20), (40, 0, 80, 20), (80, 0, 200, 20)]
    row = [(0, 20, 40, 40), (40, 20, 80, 40), (80, 20, 200, 40)]
    words = [_word("واحد", 10, 30, 6, 14), _word("حجم", 50, 70, 6, 14), _word("فعالیت", 120, 150, 6, 14),
             _word("مترمکعب", 5, 35, 26, 34), _word("46", 55, 65, 26, 34), _word("بتن", 150, 170, 26, 34)]
    assert build_grid([header, row], words) == [["فعالیت", "حجم", "واحد"], ["بتن", "46", "مترمکعب"]]


def test_reads_a_drawn_table_from_a_real_pdf(tmp_path):
    path = tmp_path / "table.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=300, height=200)
        for y in (40, 60, 80):
            page.draw_line((20, y), (280, y))
        for x in (20, 100, 180, 280):
            page.draw_line((x, 40), (x, 80))
        for x, y, text in [(30, 54, "m3"), (110, 54, "46"), (190, 54, "first"), (30, 74, "m2"), (110, 74, "9"), (190, 74, "second")]:
            page.insert_text((x, y), text)
        document.save(path)
    assert page_loader(str(path), 0)() == [["first", "46", "m3"], ["second", "9", "m2"]]
    assert page_loader(str(path), 5)() is None  # a failure never breaks the file: the pypdf reading is used


def test_table_reading_replaces_cut_descriptions_and_recovers_rows():
    current = _sheet(["اجرای آسفال", "12750", "مترمربع"])
    better = _sheet(["اجرای آسفالت بیندر", "12750", "مترمربع"], ["شاتکریت لایه اول", "2960", "مترمربع"])
    assert rejection_reason(current, better) is None


@pytest.mark.parametrize(("rows", "reason"), [
    ([["اجرای آسفالت بیندر", "12750", "مترمربع"]], "missing_quantity"),
    ([["ثقغفع هخحجچ", "12750", "مترمربع"], ["پی کنی", "45", "مترمکعب"]], "different_text"),
    ([["اجرای آسفالت بیندر", "12750", "؟"], ["پی کنی", "45", "مترمکعب"]], "lost_units"),
    ([["اجرای \ufffd", "12750", "مترمربع"], ["پی کنی", "45", "مترمکعب"]], "garbled_text"),
    ([], "no_table"),
])
def test_a_worse_table_reading_is_rejected(rows, reason):
    current = _sheet(["اجرای آسفالت", "12750", "مترمربع"], ["پی کنی", "45", "مترمکعب"])
    assert rejection_reason(current, _sheet(*rows)) == reason


def test_adopted_sheet_keeps_site_and_basis_of_the_first_reading():
    first = [["گزارش پروژه تونل شمالی در ماه آبان"], HEADER, ["اجرای آسفال", "10", "مترمربع"]]
    sheet = SheetData("درآمد", "visible", lambda: first, _table_loader=lambda: [HEADER, ["اجرای آسفالت", "10", "مترمربع"]])
    current = parse_income_sheet(sheet.name, sheet.rows(), LEX, None, None, "planned")
    chosen, grid, reason = _prefer_table_reading(sheet, current, LEX)
    assert reason is None and grid is not first
    assert (chosen.site_name, chosen.basis, chosen.lines[0].description_raw) == ("تونل شمالی", "planned", "اجرای آسفالت")

    sheet = SheetData("درآمد", "visible", lambda: first)  # an Excel sheet has no second reading
    assert _prefer_table_reading(sheet, current, LEX) == (current, first, "no_table")


def test_human_decisions_follow_a_row_whose_description_is_now_read_in_full():
    before = [(1, "p1", Decimal(10), "cut"), (1, "p1", Decimal(20), "same"), (1, "p1", Decimal(30), "x"), (1, "p1", Decimal(30), "y")]
    after = [(1, "p1", Decimal(10), "whole"), (1, "p1", Decimal(20), "same"), (1, "p1", Decimal(30), "z"), (1, "p1", Decimal(30), "w")]
    # "same" did not change; "x" shares its quantity with another group, so nothing is guessed for it
    assert carried_keys(before, after, {"cut", "same", "x"}) == {"cut": "whole"}


BINDER = next(iter(Path("eval/volume_report").glob("*/گلومک/EVM پیش بینی هفته چهارم آذر*.pdf")), None)


@pytest.mark.skipif(BINDER is None, reason="Sample PDF not present in eval/")
def test_reported_page_reads_binder_asphalt_and_formwork_in_full(monkeypatch):
    monkeypatch.setenv("VR_PDF_TABLE_READER", "true")
    result = extract_file(str(BINDER), LEX)
    descriptions = [line.description_raw for sheet in result.sheets for line in sheet.lines]
    assert "اجرای آسفالت بیندر" in descriptions
    assert "قالب بندی دیوار تا 2 متر" in descriptions
    assert not {"قال", "اجرای آسفال"} & set(descriptions)
