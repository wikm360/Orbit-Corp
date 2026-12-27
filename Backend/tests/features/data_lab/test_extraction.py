from datetime import date
from decimal import Decimal

from openpyxl import Workbook

from app.features.data_lab import detect
from app.features.data_lab.extraction.classify import contractor_category, machine_count, machine_family
from app.features.data_lab.extraction.engine import clean_project_name, extract_grids, extract_sheet
from app.features.data_lab.extraction.grid import read_grids
from app.features.data_lab.service import week_of
from tests.features.data_lab.builders import evm_cells, expense_cells, grid, income_cells


def _records(sheet, dataset):
    return [r for r in sheet.records if r.dataset == dataset]


def test_expense_sheet_reads_every_section_and_reconciles_to_the_grand_total():
    sheet, info = extract_sheet(grid(expense_cells()))
    assert (info["kind"], info["status"], info["project"], info["basis"]) == ("expense", "extracted", "الف", "actual")
    assert sheet.meta["reconciliation"]["status"] == "reconciled", sheet.meta["reconciliation"]

    machines = _records(sheet, "machine")
    assert [(m.data["family"], m.data["code"], m.data["cost"], m.data["paid_hours"]) for m in machines] == [
        ("bulldozer", "11-1", Decimal(500_000), Decimal(50)), ("truck", "22-2", Decimal(300_000), Decimal(30))]
    assert machines[0].data["ready"] == 10 and machines[1].data["no_driver"] == 40

    summary = [r for r in _records(sheet, "contractor") if r.data["level"] == "summary"]
    assert [(r.data["category"], r.data["amount"]) for r in summary] == [("rental", Decimal(600_000)), ("work", Decimal(400_000))]
    assert summary[0].data["machine_family"] == "bulldozer" and summary[0].data["machine_count"] == 2
    detail = [r for r in _records(sheet, "contractor") if r.data["level"] == "detail"]
    assert [r.data["contractor"] for r in detail] == ["پیمانکار یک", "پیمانکار دو"]
    assert detail[0].data["group_title"] == "اجاره 2 دستگاه بلدوزر"

    items = {(r.data["kind"], r.data["name"]): r.data["amount"] for r in _records(sheet, "cost_item")}
    assert items[("materials", "سیمان")] == 300_000 and items[("labor", "نیروی انسانی")] == 200_000
    assert items[("running", "خوراک و پذیرایی")] == 150_000 and items[("running", "آب و برق")] == 20_000

    totals = {r.data["kind"]: r.data["amount"] for r in _records(sheet, "total")}
    assert totals["period"] == 2_470_000 and totals["project_to_date"] == 90_000_000
    assert info["coverage"]["unknown"] == 0, [b.note for b in sheet.blocks if b.status == "unknown"]


def test_unlabeled_contractor_subtotal_is_not_counted_as_a_row():
    sheet, _ = extract_sheet(grid(expense_cells(contractor_total_label=False)))
    summary = [r for r in _records(sheet, "contractor") if r.data["level"] == "summary"]
    assert len(summary) == 2
    block = next(b for b in sheet.blocks if b.kind == "contractors")
    assert (block.declared_total, block.computed_total, block.check) == (1_000_000, 1_000_000, "reconciled")


def test_a_wrong_or_missing_grand_total_is_reported_not_hidden():
    sheet, _ = extract_sheet(grid(expense_cells(grand_total=3_000_000)))
    assert sheet.meta["reconciliation"]["status"] == "mismatch"
    assert "530,000" in sheet.meta["reconciliation"]["reason"]
    sheet, _ = extract_sheet(grid(expense_cells(grand_total=None)))
    assert sheet.meta["reconciliation"]["status"] == "no_total"


def _paged_expense() -> list:
    """The sheet of `expense_cells` printed on three PDF pages, as some companies export it."""
    cells = expense_cells()
    first = {(r, c): v for (r, c), v in cells.items() if r <= 5 and c < 14 and (r, c) != (4, 0) and not (r == 4 and c < 9)}
    # Page 2: the rest of the machine table (no header) beside the materials table (no «شرح | مقدار» line).
    second = {(0, c): v for (r, c), v in cells.items() if r == 4 and c < 9}
    second.update({(1, 0): "جمع (ریال)", (1, 8): 800_000, (0, 9): "3 - هزینه مصالح"})
    for row, (name, quantity, price) in enumerate((("سیمان", 2, 100_000), ("میلگرد", 4, 25_000)), start=1):
        second.update({(row + 1, 9): name, (row + 1, 10): quantity, (row + 1, 11): price, (row + 1, 12): quantity * price})
    # Page 3: labour, running costs and the grand total, in columns of its own.
    third = {(r - 11, c - 5): v for (r, c), v in cells.items() if 11 <= r <= 16 and 9 <= c < 14}
    third.update({(7, 0): "جمع کل هزینه‌ها هفته (ریال)", (7, 4): 2_470_000})
    return [grid(part, f"هزینه الف (صفحه {n})", index=n - 1, source="pdf-table") for n, part in enumerate((first, second, third), start=1)]


def test_an_expense_sheet_printed_over_several_pages_is_read_and_reconciled_as_one():
    results = extract_grids(_paged_expense(), "هزینه.pdf")
    assert [(info["kind"], info["status"], info["project"]) for _, info in results] == [("expense", "extracted", "الف")] * 3
    head, second, third = (sheet for sheet, _ in results)
    check = head.meta["reconciliation"]
    assert (check["status"], Decimal(check["computed"])) == ("reconciled", Decimal(2_470_000)), check
    assert len(check["pages"]) == 3
    assert "reconciliation" not in second.meta and "reconciliation" not in third.meta  # one sheet, one check
    assert [r.data["name"] for r in _records(second, "machine")] == ["کمپرسی آمیکو"]
    assert {r.data["name"] for r in _records(second, "cost_item")} == {"سیمان", "میلگرد"}
    assert {r.data["kind"] for r in _records(third, "cost_item")} == {"labor", "running"}
    assert results[1][1]["reason"] == "ادامه‌ی «هزینه الف (صفحه 1)»"


def test_rental_income_counted_in_machines_is_an_income_sheet():
    cells = {(0, 0): "درآمد پروژه اجاره دستگاه"}
    for column, title in enumerate(("شرح", "فعالیت", "تعداد دستگاه", "واحد", "قیمت واحد", "کل")):
        cells[(2, column)] = title
    for column, value in enumerate((None, "اجاره دستگاه کمپرسی", 3, "عدد", 900_000, 2_700_000)):
        if value is not None:
            cells[(3, column)] = value
    sheet, info = extract_sheet(grid(cells, "درآمد الف"))
    assert info["kind"] == "income"
    assert [(r.data["quantity"], r.data["amount"]) for r in _records(sheet, "income")] == [(3, 2_700_000)]


def test_what_no_extractor_claims_becomes_a_visible_unknown_block():
    cells = expense_cells()
    cells[(40, 3)] = "جدول محاسبه‌ی وزن تیرآهن"
    cells[(41, 3)] = 1234.5
    sheet, info = extract_sheet(grid(cells))
    unknown = [b for b in sheet.blocks if b.status == "unknown"]
    assert info["coverage"]["unknown"] == 2 and len(unknown) == 1
    assert "تیرآهن" in unknown[0].note and (unknown[0].r0, unknown[0].r1) == (40, 41)
    coverage = info["coverage"]
    assert coverage["cells"] == coverage["extracted"] + coverage["ignored"] + coverage["unknown"]


def test_hidden_sheets_and_cumulative_working_sheets_never_become_facts():
    for kwargs, block in (({"visibility": "hidden"}, "hidden_sheet"), ({"name": "تجمعی هزینه پیمانکاران"}, "cumulative_log")):
        sheet, info = extract_sheet(grid(expense_cells(), **kwargs))
        assert info["status"] == "ignored" and not sheet.records
        assert [b.kind for b in sheet.blocks] == [block]


def test_unrecognised_sheet_is_unknown_as_a_whole():
    sheet, info = extract_sheet(grid({(0, 0): "یادداشت آزاد", (3, 1): 5000}, name="متفرقه"))
    assert (info["kind"], info["status"]) == ("other", "unknown")
    assert sum(1 for b in sheet.blocks if b.status == "unknown") >= 1


def test_forecast_sheets_are_marked_planned():
    _, info = extract_sheet(grid(expense_cells()), "گزارش پیش بینی هفتگی.xlsx")
    assert info["basis"] == "planned"


def test_evm_is_read_by_header_and_million_rial_sheets_are_scaled():
    for scale, flagged in ((1, False), (1_000_000, True)):
        sheet, info = extract_sheet(grid(evm_cells(scale), name="EVM M"))
        assert info["kind"] == "evm"
        (row,) = _records(sheet, "evm")
        assert row.data["ev"] == 54_000_000_000 and row.data["ev_net"] == 41_000_000_000 and row.data["ac"] == 40_000_000_000
        assert row.data["pv"] == 60_000_000_000 and row.data["bcws"] == 60_000_000_000
        assert row.data["notes"] == "کمبود قیر"
        assert ("scaled_from_million_rial" in row.flags) is flagged


def test_income_lines_footer_and_comparison_box():
    sheet, info = extract_sheet(grid(income_cells(), name="درآمد الف"))
    assert (info["kind"], info["project"]) == ("income", "الف")
    (line,) = _records(sheet, "income")  # the zero-volume price-list row is not a record
    assert (line.data["description"], line.data["quantity"], line.data["amount_factored"], line.data["adjustment"]) == ("خاکبرداری", 10, 13_000, 500)
    totals = {r.data["kind"]: r.data["amount"] for r in _records(sheet, "total")}
    assert totals == {"statement_with_factors": 13_000, "box_income": 10_000, "box_expense": 8_000, "box_profit": 2_000}
    assert sheet.meta["reconciliation"]["status"] == "reconciled"


def test_reader_keeps_hidden_rows_and_hidden_sheets(tmp_path):
    workbook = Workbook()
    first = workbook.active
    first.title = "هزینه"
    first.append(["الف", 1])
    first.append(["مخفی", 2])
    first.row_dimensions[2].hidden = True
    second = workbook.create_sheet("قدیمی")
    second.append(["x"])
    second.sheet_state = "hidden"
    path = tmp_path / "f.xlsx"
    workbook.save(path)
    grids = read_grids(str(path))
    assert [(g.name, g.visibility) for g in grids] == [("هزینه", "visible"), ("قدیمی", "hidden")]
    assert grids[0].rows == [["الف", 1], ["مخفی", 2]] and grids[0].hidden_rows == {1}


def test_files_of_one_week_group_together_although_their_dates_differ():
    assert week_of(date(2026, 11, 22), date(2026, 11, 29)) == week_of(date(2026, 11, 23), date(2026, 11, 30)) == date(2026, 11, 23)
    assert week_of(date(2026, 11, 30), date(2026, 12, 6)) == date(2026, 11, 30)
    assert week_of(date(2026, 10, 23), date(2026, 11, 21)) == date(2026, 10, 23)  # a monthly plan is not a week
    assert week_of(None, None) is None


def test_classification():
    assert machine_family("بلدوزر کوماتسو 155") == "bulldozer"
    assert machine_family("تانکر سوخت") == "tanker"
    assert machine_family("کمپرسی بی بن") == "truck"
    assert machine_count("اجاره 6دستگاه بیل مکانیکی") == 6
    assert contractor_category("اجاره 5دستگاه بلدوزر") == "rental"
    assert contractor_category("پیمانکار ابنیه") == "work"
    assert contractor_category("پیمانکار حمل مصالح") == "transport"
    assert contractor_category("خرید آب") == "purchase"
    assert contractor_category("نقشه بردار") == "services"
    assert contractor_category("علی محمدی") == "unknown"


def test_project_names_drop_page_numbers_and_dates():
    assert clean_project_name("هزینه خاش (صفحه 9)") == "خاش"
    assert clean_project_name("درآمدمیرجاوه") == "میرجاوه"
    assert clean_project_name("Sheet1") is None


def test_periods_including_a_month_crossing_and_company_matching():
    reference = date(2026, 11, 29)
    assert detect.parse_period("از 1405/09/02 لغایت 1405/09/08", reference) == (date(2026, 11, 23), date(2026, 11, 29))
    assert detect.parse_period("گزارش هفتگی از 25 الی 01 آذر ماه", reference) == (date(2026, 11, 16), date(2026, 11, 22))
    assert detect.parse_period("از 1405/08/02 لغایت 1405/09/08", reference) is None  # a typo spanning five weeks

    sheets = [grid({(0, 0): "شرکت آبادگران رفاه نصر"})]
    known = [("آبادگران", []), ("گلومک سازه", ["گلومک"])]
    assert detect.match_company(known, "EVM.xlsx", sheets) == "آبادگران"
    assert detect.match_company(known, "EVM گلومک.pdf", sheets) == "گلومک سازه"  # the file name wins
    assert detect.company_from_titles(sheets) == "شرکت آبادگران رفاه نصر"
