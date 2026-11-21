"""Unit-price extraction tests (coefficient layout only) and the analytics primitives. No DB, no files."""

from decimal import Decimal

from app.features.volume_report.analytics import achievement_rows, expense_summary, evm_series, trust_rows
from app.features.volume_report.extraction.line_prices import parse_line_prices


def _coefficient_rows() -> list[list]:
    return [
        ["گزارش درآمد  پروژه \"چنگوله\"", "", "", "", "", "", "", "درآمد تعدیل"],
        ["درآمد صورت وضعیت", "", "", "", "", "", "", "", "", "", "", "", "", ""],
        ["شرح", "فعالیت", "درصد/حجم", "واحد", "قیمت واحد", "کل", "ضریب بالاسری", "ضریب منطقه ای", "ضریب پیشنهادی", "کل با اعمال ضرایب", "فصل", "مبلغ فصل", "شاخص مبنا", "شاخص کارکرد", "ضریب تعدیل", "مبلغ تعدیل (ریال)"],
        ["خدمات مهندسی", "", "مقطوع", 211650204822, 0, 1, 1, 1, 0, "", 0, 10088.55, 21500.42, 1.0746, 0],
        ["عملیات خاکبرداری", 4156, "", "متر مکعب", 1994410.22, 8288768888.21, 1, 1, 1, 8288768888.21, "", 8288768888.21, 10432.4, 21288.80, 0.9886, 8194370091.69],
        ["عملیات ساب بیس", 698, "", "متر مکعب", 5669921.58, 3957605264.55, 1, 1, 1, 3957605264.55, "", 3957605264.55, 10432.4, 21288.80, 0.9886, 3912533049.47],
        ["جمع", None, None, None, None, 12246377152.76, None, None, None, 12246377152.76],
    ]


def test_coefficient_layout_prices_are_read():
    parsed = parse_line_prices(" درآمد  چنگوله", _coefficient_rows())
    assert parsed is not None
    assert [r.row_no for r in parsed.rows] == [4, 5, 6]
    assert parsed.rows[0].kind == "lump"
    assert parsed.rows[0].unit_price == Decimal("211650204822")
    assert parsed.rows[0].base_total is None  # a مقطوع row's later cells are shifted coefficients: not trusted
    assert parsed.rows[1].kind == "quantity"
    assert parsed.rows[1].unit_price == Decimal("1994410.2200")
    assert parsed.rows[1].base_total == Decimal("8288768888.2100")
    assert parsed.rows[1].adjusted_total == Decimal("8288768888.2100")  # «کل با اعمال ضرایب» قبل از تعدیل
    assert parsed.rows[2].description == "عملیات ساب بیس"


def test_plain_layout_returns_none():
    rows = [
        ["گزارش درآمد", ""],
        ["ردیف", "فعالیت", "واحد", "حجم", "قیمت", "ریال"],
        ["", "خاکبرداری", "متر مکعب", 4156, 1000, 4156000],
    ]
    assert parse_line_prices("درآمد", rows) is None


def test_achievement_and_anomalies():
    current = [
        {"period_end": "2026-11-15", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "excavation", "unit": "m3", "basis": "planned", "qty": Decimal(3500)},
        {"period_end": "2026-11-15", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "excavation", "unit": "m3", "basis": "actual", "qty": Decimal(4156)},
        {"period_end": "2026-11-15", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "fill", "unit": "m3", "basis": "planned", "qty": Decimal(500)},
    ]
    previous = [
        {"period_end": "2026-11-08", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "excavation", "unit": "m3", "basis": "planned", "qty": Decimal(3500)},
        {"period_end": "2026-11-08", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "excavation", "unit": "m3", "basis": "actual", "qty": Decimal(4100)},
        {"period_end": "2026-11-08", "company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "item": "fill", "unit": "m3", "basis": "actual", "qty": Decimal(799)},
    ]
    rows = {r["item"]: r for r in achievement_rows(current, previous)}
    assert rows["excavation"]["ach_pct"] == 118.7
    assert rows["excavation"]["stale_plan"] is True  # the same 3500 plan two weeks in a row
    assert rows["fill"]["missing_actual"] is True  # planned 500, no actual, but had 799 last week
    assert rows["fill"]["ach_pct"] is None


def test_evm_series_marks_period_income_semantics():
    rows = [
        {"period_end": "2026-11-08", "company_id": "c1", "company": "محور گستر", "project": "چنگوله", "pv": None, "ev": Decimal("65495040000"), "ev_net": None, "ac": None, "cpi": None, "spi": None},
        {"period_end": "2026-11-15", "company_id": "c1", "company": "محور گستر", "project": "چنگوله", "pv": None, "ev": Decimal("67105439599"), "ev_net": None, "ac": None, "cpi": None, "spi": None},
    ]
    incomes = {("2026-11-15", "c1"): {Decimal("67105439599")}}
    series = evm_series(rows, incomes)
    assert len(series) == 1 and len(series[0]["points"]) == 2
    assert series[0]["points"][0]["ev_is_period_income"] is False
    assert series[0]["points"][1]["ev_is_period_income"] is True


def test_trust_score():
    stats = [
        {"company_id": "c1", "company": "تمیز", "lines_total": 100, "lines_unmatched": 2, "warnings": 1, "unconfirmed_sites": 0, "open_questions": 0},
        {"company_id": "c2", "company": "شلوغ", "lines_total": 100, "lines_unmatched": 25, "warnings": 5, "unconfirmed_sites": 4},
    ]
    rows = trust_rows(stats)
    assert rows[0]["score"] == 97.2  # 100 − 40×2% unmatched − 2×1 warning
    assert rows[0]["score"] > rows[1]["score"]
    assert rows[1]["unmatched_pct"] == 25.0


def test_expense_summary_no_double_counting():
    rows = [
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "machine", "name": "کمپرسی", "statuses": {"active": 265, "broken": 1}, "hours": Decimal(275), "cost": Decimal("4384000000"), "headcount": None, "cost_kind": None},
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "machine", "name": None, "statuses": {}, "hours": None, "cost": Decimal("11583500000"), "headcount": None, "cost_kind": None},
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "material", "name": "سیمان", "statuses": {}, "hours": None, "cost": Decimal("2204800000"), "headcount": None, "cost_kind": None},
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "labor", "name": None, "statuses": {}, "hours": None, "cost": Decimal("15314300315"), "headcount": Decimal(89), "cost_kind": None},
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "total", "name": None, "statuses": {}, "hours": None, "cost": Decimal("51537828191"), "headcount": None, "cost_kind": "month"},
        {"company_id": "c1", "company": "محور گستر", "site_id": "s1", "site": "چنگوله", "section": "total", "name": None, "statuses": {}, "hours": None, "cost": Decimal("49005761010"), "headcount": None, "cost_kind": "project_to_date"},
    ]
    summary = expense_summary(rows, {("c1", "s1"): Decimal("67105439599")})
    assert len(summary) == 1
    entry = summary[0]
    assert entry["machines"] == 1 and entry["machines_active"] == 1 and entry["machines_broken"] == 1
    assert entry["headcount"] == 89
    # only section totals + the labor line: machine detail (4.38B) and material detail (2.2B) must not be summed again
    assert entry["cost"] == float(Decimal("26897800315"))
    assert entry["cost_month"] == 51537828191.0
    assert entry["cost_project_to_date"] == 49005761010.0
    assert entry["cost_to_value"] == 0.77
