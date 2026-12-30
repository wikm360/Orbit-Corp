"""Pure parsers + import endpoints (dry-run/apply, duplicates, project matching) + download templates."""

import csv
import io

import openpyxl
import pytest

from app.features.technical_office.extraction import (
    CONTRACT_COLUMNS,
    STATEMENT_COLUMNS,
    parse_contracts_csv,
    parse_incomes_csv,
    parse_statements_csv,
)
from app.features.technical_office.export import INCOME_IMPORT_COLUMNS
from app.features.technical_office.jalali import parse_jalali_date
from tests.features.technical_office.conftest import make_super_admin_and_user

CONTRACTS_CSV = (
    "ردیف,نام پروژه,استان,رشته کار,زمینه اجرایی,شماره قرارداد,تاریخ قرارداد,مبلغ قرارداد,کارفرما,مدت پیمان (ماه),پیمانکار,دستگاه نظارت,کد طرح\n"
    '1,"بم - زاهدان - میرجاوه قطعه 3-ب",کرمان,راه و ترابری,راه اصلی و بزرگراه,15487,1391/05/24,"187845000000",راه و شهرسازی,12,شرکت محورگستر شرق,مهندسین مشاور طرح و توسعه,1303016062\n'
    '2,"بم - زاهدان - میرجاوه قطعه 3-ب (تکمیلی)",کرمان,راه و ترابری,بهسازی,15488,1391/05/24,"بدمبلغ",راه و شهرسازی,,شرکت محورگستر شرق,,\n'
)

STATEMENTS_CSV = (
    "نام پروژه,شماره قرارداد,نوع صورت‌وضعیت,شماره صورت‌وضعیت,دوره,مبلغ,قطعی؟,تایید پیمانکار,تاریخ تایید پیمانکار,تایید مشاور,تاریخ تایید مشاور,تایید کارفرما,تاریخ تایید کارفرما\n"
    'بم - زاهدان - میرجاوه قطعه 3-ب,15487,تعدیل,قطعی,1391/05/24 تا 1402/11/15,67406063782,بله,بله,1402/11/20,بله,1402/11/20,بله,1402/11/20\n'
    'بم - زاهدان - میرجاوه قطعه 3-ب,15487,تعدیل,قطعی,1402/11/15,999,خیر,خیر,,خیر,,خیر,\n'
    'بم - زاهدان - میرجاوه قطعه 3-ب,15487,نوع نامعلوم,3,1402/11/15,100,خیر,خیر,,خیر,,خیر,\n'
)


def test_contract_parser_reads_values_verbatim_and_flags_bad_amounts():
    result = parse_contracts_csv(CONTRACTS_CSV)
    assert len(result.rows) == 1 and len(result.errors) == 1
    row = result.rows[0]
    assert row.row == 2
    assert row.contract_no == "15487"
    assert str(row.amount) == "187845000000"
    assert row.duration_months == 12
    assert row.contractor_company == "شرکت محورگستر شرق"
    assert result.errors[0]["row"] == 3 and "invalid amount" in result.errors[0]["error"]


def test_statement_parser_normalizes_headers_and_splits_period():
    result = parse_statements_csv(STATEMENTS_CSV)
    assert len(result.rows) == 2 and len(result.errors) == 1  # unknown type rejected with row number
    first = result.rows[0]
    assert first.type == "تعدیل"
    # Single «دوره» value = تا تاریخ; explicit ranges still split into (from, to).
    assert (first.period_from, first.period_to) == ("1391/05/24", "1402/11/15")
    assert first.is_final is True
    assert first.contractor_approved and first.contractor_approved_at is not None
    assert first.contractor_approved_at.date() == parse_jalali_date("1402/11/20")


def test_parser_accepts_xlsx_and_zwnj_free_headers():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    # Headers deliberately typed with ZWNJ variations; data as real numbers/dates.
    sheet.append(["نام پروژه", "شماره قرارداد", "نوع صورت\u200cوضعیت", "شماره صورت\u200cوضعیت", "دوره", "مبلغ", "قطعی؟"])
    sheet.append(["پروژه X", "100", "وضعیت", "1", "1402/05/01", 12345, "بله"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    result = parse_statements_csv(buffer.getvalue())
    assert len(result.rows) == 1 and result.rows[0].type == "وضعیت"
    assert str(result.rows[0].amount) == "12345"
    assert result.rows[0].is_final is True


def test_legacy_project_per_sheet_xlsx_extracts_delta_amounts_and_formulas():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "پروژه آزمایشی"
    sheet["A1"] = "شرح پروژه"
    sheet["A2"], sheet["D2"], sheet["G2"] = "وضعیت", "تعدیل", "مابه التفاوت"
    sheet["A3"], sheet["B3"], sheet["C3"] = "پیمانکار", "مشاور", "کارفرما"

    # Status cumulative totals: 100, then 250 with no period, then a formula to 300.
    sheet["C4"], sheet["A5"], sheet["A6"] = 1, "منتهی به 1404/01/31", 100
    sheet["B7"], sheet["A9"] = 2, 250
    sheet["C10"], sheet["A11"], sheet["A12"] = 3, "1404/03/31", "=A9+50"
    # Adjustment cumulative total decreases, representing a correction.
    sheet["F4"], sheet["D5"], sheet["D6"] = 1, "1404/01/31", 200
    sheet["D7"], sheet["E7"], sheet["D8"], sheet["D9"] = "قطعی", 2, "1404/02/31", 150

    payload = io.BytesIO()
    workbook.save(payload)
    result = parse_statements_csv(payload.getvalue(), "legacy.xlsx")
    assert result.errors == [] and len(result.rows) == 5
    status = [row for row in result.rows if row.type == "وضعیت"]
    assert [str(row.amount) for row in status] == ["100", "150", "50"]
    assert status[1].period_to is None  # missing period is retained as NULL
    adjustment = [row for row in result.rows if row.type == "تعدیل"]
    assert str(adjustment[1].amount) == "-50" and adjustment[1].is_final


@pytest.mark.asyncio
async def test_legacy_workbook_import_matches_existing_contract_by_sheet_name(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    wrong_contract = await client.post(
        "/api/v1/technical-office/contracts",
        json={
            "contract_no": "393/3120",
            "contractor_company": "پیمانکار قطعه اول",
            "project_name": "احداث باند دوم محور خرامه نیریز",
        },
        headers=root,
    )
    correct_contract = await client.post(
        "/api/v1/technical-office/contracts",
        json={
            "contract_no": "7911",
            "contractor_company": "پیمانکار قطعه دوم",
            "project_name": "طراحی و بهسازی قطعه 2 محور خرامه-نیریز در استان فارس",
            "contract_date": "1403/12/01",
        },
        headers=root,
    )
    assert wrong_contract.status_code == 201 and correct_contract.status_code == 201

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "خرامه نیریز - قطعه دو"
    sheet["A1"] = "خرامه نی‌ریز"
    sheet["A2"] = "وضعیت"
    sheet["A3"], sheet["B3"], sheet["C3"] = "پیمانکار", "مشاور", "کارفرما"
    sheet["C4"] = 1
    sheet["A5"] = "منتهی به 1404/01/31"
    sheet["A6"] = 100
    sheet["C7"] = 2
    sheet["A8"] = "منتهی به 1404/02/31"
    sheet["A9"] = 250
    payload = io.BytesIO()
    workbook.save(payload)

    dry_run = await client.post(
        "/api/v1/technical-office/import/statements",
        files={"file": ("legacy.xlsx", payload.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=root,
    )
    assert dry_run.status_code == 200
    assert dry_run.json()["new_count"] == 2 and dry_run.json()["error_count"] == 0, dry_run.json()

    applied = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("legacy.xlsx", payload.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=root,
    )
    assert applied.status_code == 200 and applied.json()["new_count"] == 2
    from sqlalchemy import select

    from app.features.technical_office.models import ToStatement

    statements = (await db_session.scalars(select(ToStatement).order_by(ToStatement.statement_no))).all()
    assert [(s.statement_no, str(s.amount), s.period_from, s.period_to) for s in statements] == [
        ("1", "100.00", "1403/12/01", "1404/01/31"),
        ("2", "150.00", "1404/01/31", "1404/02/31"),
    ]
    assert all(str(s.contract_id) == correct_contract.json()["id"] for s in statements)


@pytest.mark.asyncio
async def test_contracts_import_dry_run_then_apply_with_duplicates_and_matching(client, db_session):
    ((root, _), (plain, _)) = await make_super_admin_and_user(client)
    from sqlalchemy import select

    from app.features.access_control.models import Team
    from app.features.projects.models import Project
    from app.features.technical_office.models import ToContract

    # An Orbit project whose name almost matches row 1's «نام پروژه» (confident match ≥ 0.90).
    team = Team(name="تیم دفتر فنی", created_by=None)
    db_session.add(team)
    await db_session.flush()
    project = Project(team_id=team.id, name="بم - زاهدان - میرجاوه قطعه 3-ب")
    db_session.add(project)
    await db_session.commit()

    # dry_run defaults to true: nothing is written.
    response = await client.post(
        "/api/v1/technical-office/import/contracts",
        files={"file": ("contracts.csv", CONTRACTS_CSV.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert response.status_code == 200
    report = response.json()
    assert report["dry_run"] is True and report["new_count"] == 1 and report["duplicate_count"] == 0
    assert report["error_count"] == 1 and report["errors"][0]["row"] == 3
    assert (await db_session.scalar(select(ToContract.id).limit(1))) is None
    matches = report["project_matches"]
    assert matches and matches[0]["confidence"] == "confident"
    assert str(matches[0]["matched_project_id"]) == str(project.id)

    apply_response = await client.post(
        "/api/v1/technical-office/import/contracts?dry_run=false",
        files={"file": ("contracts.csv", CONTRACTS_CSV.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert apply_response.json()["new_count"] == 1
    contract = (await db_session.scalars(select(ToContract))).one()
    assert contract.contract_no == "15487" and str(contract.project_id) == str(project.id)

    # Re-importing the same file: the row is now a duplicate.
    again = await client.post(
        "/api/v1/technical-office/import/contracts",
        files={"file": ("contracts.csv", CONTRACTS_CSV.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert again.json()["duplicate_count"] == 1 and again.json()["new_count"] == 0


@pytest.mark.asyncio
async def test_statements_import_attaches_and_creates_implicit_contracts(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract_response = await client.post(
        "/api/v1/technical-office/contracts",
        json={"contract_no": "15487", "contractor_company": "شرکت محورگستر شرق", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب"},
        headers=root,
    )
    contract = contract_response.json()

    response = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("statements.csv", STATEMENTS_CSV.encode("utf-8"), "text/csv")},
        headers=root,
    )
    report = response.json()
    assert report["new_count"] == 1 and report["duplicate_count"] == 1 and report["error_count"] == 1

    from sqlalchemy import select

    from app.features.technical_office.models import ToContract, ToStatement

    statements = (await db_session.scalars(select(ToStatement))).all()
    assert len(statements) == 1
    assert str(statements[0].contract_id) == contract["id"]
    assert statements[0].statement_no == "قطعی" and statements[0].is_final is True
    assert statements[0].period_from == "1391/05/24" and statements[0].period_to == "1402/11/15"

    # An unknown contract number creates an implicit contract; the company is inferred
    # from the closest project name (same project → same contractor) or the placeholder.
    unknown_csv = STATEMENTS_CSV.splitlines()[0] + "\n" + STATEMENTS_CSV.splitlines()[1].replace("15487", "99999")
    response = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("statements.csv", unknown_csv.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert response.json()["new_count"] == 1
    implicit = (await db_session.scalars(select(ToContract).where(ToContract.contract_no == "99999"))).one()
    assert implicit.contractor_company == "شرکت محورگستر شرق"  # inferred from the matching project name

    stranger_csv = STATEMENTS_CSV.splitlines()[0] + "\n" + STATEMENTS_CSV.splitlines()[1].replace(
        "15487", "88888"
    ).replace("بم - زاهدان - میرجاوه قطعه 3-ب", "معدن طلای قلقله کردستان")
    response = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("statements.csv", stranger_csv.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert response.json()["new_count"] == 1
    stranger = (await db_session.scalars(select(ToContract).where(ToContract.contract_no == "88888"))).one()
    assert stranger.contractor_company == "نامشخص"

    # Regression: a shamsi period with a typo longer than 10 chars is stored verbatim, not a 500.
    typo_csv = STATEMENTS_CSV.splitlines()[0] + "\n" + STATEMENTS_CSV.splitlines()[1].replace(
        "1391/05/24 تا 1402/11/15", "11403/10/28"
    ).replace("15487", "77777")
    response = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("statements.csv", typo_csv.encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert response.status_code == 200 and response.json()["new_count"] == 1
    typo_statement = (await db_session.scalars(select(ToStatement).where(ToStatement.period_to == "11403/10/28"))).one()
    assert typo_statement.statement_no == "قطعی"
    assert typo_statement.period_from is None  # first of its kind has no previous تا تاریخ


@pytest.mark.asyncio
async def test_import_templates_have_import_columns_and_guide_row(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    csv_bytes = (await client.get("/api/v1/technical-office/import/template/contracts?format=csv", headers=root)).content
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    assert rows[0] == CONTRACT_COLUMNS and rows[1][1].startswith("نمونه")

    xlsx_bytes = (await client.get("/api/v1/technical-office/import/template/statements?format=xlsx", headers=root)).content
    sheet = openpyxl.load_workbook(io.BytesIO(xlsx_bytes)).active
    assert [c.value for c in sheet[1]] == STATEMENT_COLUMNS

    assert (await client.get("/api/v1/technical-office/import/template/bogus", headers=root)).status_code == 404


# The company's weekly income file is an HTML table with a .xls extension (real sample shape).
INCOME_HTML_XLS = """<html><head><meta charset="utf-8"></head><body dir="rtl"><table>
<tr><th>پروژه</th><th>نوع</th><th>شماره</th><th>ناخالص</th><th>خالص درآمد</th><th>تاریخ نامه</th><th>گردش کار</th></tr>
<tr><td>بم - زاهدان - میرجاوه قطعه 3-ب</td><td>تعدیل</td><td>قطعی</td><td>67,406,063,782 ریال</td><td>66,327,566,761 ریال</td><td>1405/09/08</td><td>تأیید نهایی ✓</td></tr>
<tr><td>بم - زاهدان - میرجاوه قطعه 3-ب</td><td>تعدیل</td><td>قطعی</td><td>1,000 ریال</td><td>984 ریال</td><td>1405/09/09</td><td>پیش‌نویس</td></tr>
<tr><td>پروژه‌ای که وجود ندارد</td><td>وضعیت</td><td>9</td><td>5 ریال</td><td>5 ریال</td><td>1405/09/09</td><td>تأیید نهایی</td></tr>
</table></body></html>"""


def test_income_parser_reads_html_disguised_xls():
    result = parse_incomes_csv(INCOME_HTML_XLS.encode("utf-8"))
    assert len(result.rows) == 3 and result.errors == []
    first = result.rows[0]
    assert first.project_name == "بم - زاهدان - میرجاوه قطعه 3-ب"
    assert first.type == "تعدیل" and first.statement_no == "قطعی"
    assert str(first.gross) == "67406063782"  # «ریال» suffix and separators stripped
    assert first.is_final is True
    assert result.rows[1].is_final is False  # «پیش‌نویس»


@pytest.mark.asyncio
async def test_incomes_import_matches_statements_and_reports_errors(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = (
        await client.post(
            "/api/v1/technical-office/contracts",
            json={"contract_no": "15487", "contractor_company": "شرکت محور گستر نصر", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب"},
            headers=root,
        )
    ).json()
    await client.post(
        f"/api/v1/technical-office/contracts/{contract['id']}/statements",
        json={"type": "تعدیل", "statement_no": "قطعی", "amount": "67406063782"},
        headers=root,
    )

    # dry_run default: nothing written; the missing-statement row is an error.
    report = (
        await client.post(
            "/api/v1/technical-office/import/incomes",
            files={"file": ("income.xls", INCOME_HTML_XLS.encode("utf-8"), "application/vnd.ms-excel")},
            headers=root,
        )
    ).json()
    assert report["dry_run"] is True
    assert report["new_count"] == 2 and report["error_count"] == 1
    assert "statement not found" in report["errors"][0]["error"]
    assert any(m["confidence"] == "confident" for m in report["project_matches"])

    applied = (
        await client.post(
            "/api/v1/technical-office/import/incomes?dry_run=false",
            files={"file": ("income.xls", INCOME_HTML_XLS.encode("utf-8"), "application/vnd.ms-excel")},
            headers=root,
        )
    ).json()
    assert applied["new_count"] == 2 and applied["duplicate_count"] == 0

    from sqlalchemy import select

    from app.features.technical_office.models import ToIncomeRegistration

    incomes = (await db_session.scalars(select(ToIncomeRegistration).order_by(ToIncomeRegistration.gross_amount.desc()))).all()
    assert len(incomes) == 2
    golden = incomes[0]
    assert int(float(golden.gross_amount)) == 67406063782
    assert golden.workflow_status.value == "final"
    assert int(float(golden.net_receivable_amount)) == 66327566761  # default rates reproduce the file's «خالص درآمد»
    assert int(float(golden.cumulative_gross_before)) == 0
    assert incomes[1].workflow_status.value == "draft"

    # Re-importing the same file: everything is a duplicate now.
    again = (
        await client.post(
            "/api/v1/technical-office/import/incomes?dry_run=false",
            files={"file": ("income.xls", INCOME_HTML_XLS.encode("utf-8"), "application/vnd.ms-excel")},
            headers=root,
        )
    ).json()
    import json as _json

    assert again["duplicate_count"] == 2 and again["new_count"] == 0, _json.dumps(again, ensure_ascii=False, default=str)


@pytest.mark.asyncio
async def test_income_import_cumulative_is_separate_per_statement_type(client, db_session):
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = (
        await client.post(
            "/api/v1/technical-office/contracts",
            json={"contract_no": "15487", "contractor_company": "شرکت محور گستر نصر", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب"},
            headers=root,
        )
    ).json()
    statement_ids = {}
    for type_name, statement_no in (("وضعیت", "1"), ("وضعیت", "2"), ("تعدیل", "1"), ("تعدیل", "2")):
        response = await client.post(
            f"/api/v1/technical-office/contracts/{contract['id']}/statements",
            json={"type": type_name, "statement_no": statement_no, "amount": "1000"},
            headers=root,
        )
        assert response.status_code == 201, response.text
        statement_ids[(type_name, statement_no)] = response.json()["id"]

    status_1_id = statement_ids[("وضعیت", "1")]
    status_income = (
        await client.post(
            f"/api/v1/technical-office/statements/{status_1_id}/incomes",
            json={"gross_amount": "100"},
            headers=root,
        )
    ).json()
    await client.post(f"/api/v1/technical-office/incomes/{status_income['id']}/finalize", headers=root)

    content = io.StringIO()
    writer = csv.writer(content)
    writer.writerow(INCOME_IMPORT_COLUMNS)
    writer.writerow(["بم - زاهدان - میرجاوه قطعه 3-ب", "15487", "تعدیل", "1", "", "", "20", "تأیید نهایی"])
    writer.writerow(["بم - زاهدان - میرجاوه قطعه 3-ب", "15487", "وضعیت", "2", "", "", "50", "تأیید نهایی"])
    writer.writerow(["بم - زاهدان - میرجاوه قطعه 3-ب", "15487", "تعدیل", "2", "", "", "30", "تأیید نهایی"])
    imported = await client.post(
        "/api/v1/technical-office/import/incomes?dry_run=false",
        files={"file": ("mixed-types.csv", content.getvalue().encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["new_count"] == 3 and imported.json()["error_count"] == 0

    from sqlalchemy import select

    from app.features.technical_office.models import ToIncomeRegistration, ToStatement

    rows = (
        await db_session.execute(
            select(ToStatement.type, ToStatement.statement_no, ToIncomeRegistration.cumulative_gross_before)
            .join(ToIncomeRegistration, ToIncomeRegistration.statement_id == ToStatement.id)
            .where(ToStatement.contract_id == contract["id"])
        )
    ).all()
    snapshots = {(type_.value, statement_no): int(cumulative) for type_, statement_no, cumulative in rows}
    assert snapshots[("وضعیت", "1")] == 0
    assert snapshots[("وضعیت", "2")] == 100
    assert snapshots[("تعدیل", "1")] == 0
    assert snapshots[("تعدیل", "2")] == 20


@pytest.mark.asyncio
async def test_income_template_has_import_columns(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    response = await client.get("/api/v1/technical-office/import/template/incomes?format=csv", headers=root)
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0] == INCOME_IMPORT_COLUMNS


@pytest.mark.asyncio
async def test_statements_import_derives_from_date_chain(client, db_session):
    """دوره values are تا-تاریخ; «از تاریخ» chains from the previous same-type statement."""
    ((root, _), _) = await make_super_admin_and_user(client)
    contract = (
        await client.post(
            "/api/v1/technical-office/contracts",
            json={"contract_no": "15487", "contractor_company": "شرکت محورگستر شرق", "project_name": "بم - زاهدان - میرجاوه قطعه 3-ب", "contract_date": "1391/05/24"},
            headers=root,
        )
    ).json()
    header, row_template = STATEMENTS_CSV.splitlines()[0], STATEMENTS_CSV.splitlines()[1]
    body = "\n".join(
        row_template.replace("تعدیل,قطعی,", f"تعدیل,{i + 1},")  # distinct statement_no per row
        .replace("67406063782", str(1000 + i))
        .replace("1391/05/24 تا 1402/11/15", until_date)
        for i, until_date in enumerate(("1401/04/31", "1401/06/31", "1401/08/30"))
    )
    response = await client.post(
        "/api/v1/technical-office/import/statements?dry_run=false",
        files={"file": ("statements.csv", (header + "\n" + body + "\n").encode("utf-8"), "text/csv")},
        headers=root,
    )
    assert response.json()["new_count"] == 3

    from sqlalchemy import select

    from app.features.technical_office.models import ToStatement

    rows = (
        await db_session.execute(
            select(ToStatement).where(ToStatement.contract_id == contract["id"]).order_by(ToStatement.period_to)
        )
    ).scalars().all()
    # First of the type starts at the contract date, the rest chain from the previous تا تاریخ.
    assert [(r.period_from, r.period_to) for r in rows] == [
        ("1391/05/24", "1401/04/31"),
        ("1401/04/31", "1401/06/31"),
        ("1401/06/31", "1401/08/30"),
    ]

    # Manual create afterwards: the form/server picks the latest تا تاریخ automatically.
    created = await client.post(
        f"/api/v1/technical-office/contracts/{contract['id']}/statements",
        json={"type": "تعدیل", "statement_no": "4", "amount": "1", "period_to": "1401/10/30"},
        headers=root,
    )
    assert created.json()["period_from"] == "1401/08/30"
    assert created.json()["period_to"] == "1401/10/30"
