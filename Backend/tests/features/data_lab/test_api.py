"""Data-lab API end to end on synthetic workbooks. Requires Postgres (like the rest of the suite)."""

import uuid
from datetime import date

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.core.database import async_session_factory
from app.features.data_lab import hooks, pipeline, queue
from app.features.volume_report import service as volume_service
from app.features.data_lab.models import LabContractorCost, LabFile, LabMachineUsage, LabProject, LabSheet
from app.features.data_lab.router import router as lab_router
from app.features.documents.models import Document, DocumentStatus
from app.features.volume_report.models import Company, PeriodType, Report, ReportFile
from app.main import app
from tests.features.data_lab.builders import evm_cells, expense_cells

API = "/api/v1/data-lab"


@pytest.fixture(autouse=True)
def lab(monkeypatch, tmp_path):
    """Switches the lab on for the test, with its queue captured instead of Redis."""
    settings = get_settings()
    monkeypatch.setattr(settings, "data_lab_enabled", True)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    jobs: list = []
    monkeypatch.setattr(queue, "enqueue_file", lambda file_id: jobs.append(file_id))
    monkeypatch.setattr(queue, "enqueue_report_import", lambda report_id, user_id: jobs.append(("report", report_id)))
    if not any(getattr(r, "path", "").startswith(f"{settings.api_prefix}/data-lab") for r in app.routes):
        app.include_router(lab_router, prefix=settings.api_prefix)
    return jobs


def _workbook(path, sheets: dict[str, dict]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, cells in sheets.items():
        sheet = workbook.create_sheet(name)
        for (r, c), value in cells.items():
            sheet.cell(row=r + 1, column=c + 1, value=value)
    workbook.save(path)
    return path.read_bytes()


async def _register(client, email):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _grant(client, admin, user_id, key):
    response = await client.put(f"/api/v1/admin/users/{user_id}/capabilities/{key}", json={"enabled": True}, headers=admin)
    assert response.status_code == 200, response.text


async def _people(client):
    """(super admin, analyst, viewer, outsider) — the first account of a fresh database is the super admin."""
    admin, _ = await _register(client, "lab-admin@example.com")
    analyst, analyst_id = await _register(client, "lab-analyst@example.com")
    viewer, viewer_id = await _register(client, "lab-viewer@example.com")
    outsider, _ = await _register(client, "lab-outsider@example.com")
    await _grant(client, admin, analyst_id, "data_lab.analyst")
    await _grant(client, admin, viewer_id, "data_lab.view")
    return admin, analyst, viewer, outsider


async def _process(file_id):
    async with async_session_factory() as db:
        await pipeline.process_file(db, uuid.UUID(str(file_id)))


async def _upload(client, headers, name, data, **form):
    response = await client.post(f"{API}/files", files=[("files", (name, data))], data=form, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["items"][0]


async def test_upload_process_and_follow_a_number_back_to_its_cells(client, tmp_path, lab):
    _, analyst, viewer, _ = await _people(client)
    data = _workbook(tmp_path / "a.xlsx", {"EVM M": evm_cells(), "هزینه الف": expense_cells()})

    item = await _upload(client, analyst, "هفته 25 آبان.xlsx", data)
    assert item["status"] == "accepted" and lab == [uuid.UUID(item["id"])]
    assert (await _upload(client, analyst, "copy.xlsx", data))["status"] == "duplicate"  # same bytes are stored once
    assert len(lab) == 1
    await _process(item["id"])

    detail = (await client.get(f"{API}/files/{item['id']}", headers=viewer)).json()
    assert detail["status"] == "ready", detail["error"]
    assert detail["company"] == "شرکت نمونه سازه"
    assert (detail["period_start"], detail["period_end"]) == ("2026-11-16", "2026-11-22")
    assert [(s["name"], s["kind"], s["status"]) for s in detail["sheets"]] == [
        ("EVM M", "evm", "extracted"), ("هزینه الف", "expense", "extracted")]
    expense = detail["sheets"][1]
    assert expense["reconciliation"]["status"] == "reconciled" and expense["project"] == "الف"

    records = (await client.get(f"{API}/sheets/{expense['id']}/records", headers=viewer)).json()["datasets"]
    contractor = records["contractor"][0]
    assert contractor["amount"] == "600000"  # money is an exact decimal string
    source = (await client.get(f"{API}/sheets/{expense['id']}/source", headers=viewer)).json()
    row = source["grid"][contractor["row_no"]]
    assert row[contractor["col_from"]] == "اجاره 2 دستگاه بلدوزر" and row[contractor["col_to"]] == 600000
    assert contractor["block_id"] in {b["id"] for b in source["blocks"]}

    files = (await client.get(f"{API}/files", headers=viewer)).json()
    assert files["total"] == 1 and files["items"][0]["stats"]["expense_checks"] == {"reconciled": 1}
    coverage = (await client.get(f"{API}/coverage", headers=viewer)).json()
    assert coverage["periods"][0]["reconciled"] == 1 and coverage["problems"] == []
    assert (await client.get(f"{API}/companies", headers=viewer)).json()[0]["name"] == "شرکت نمونه سازه"


async def test_reprocessing_rebuilds_instead_of_duplicating_and_delete_removes_everything(client, tmp_path, lab):
    _, analyst, _, _ = await _people(client)
    data = _workbook(tmp_path / "a.xlsx", {"هزینه الف": expense_cells(grand_total=9_000_000)})
    item = await _upload(client, analyst, "a.xlsx", data, company="شرکت ب", period_start="2026-01-03", period_end="2026-01-09")
    await _process(item["id"])
    assert (await client.post(f"{API}/files/{item['id']}/reprocess", headers=analyst)).status_code == 202
    await _process(item["id"])

    async with async_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(LabMachineUsage)) == 2
        assert await db.scalar(select(func.count()).select_from(LabProject)) == 1
        fact = (await db.execute(select(LabContractorCost).limit(1))).scalar_one()
        assert (fact.period_start, fact.period_end) == (date(2026, 1, 3), date(2026, 1, 9))  # the given period wins
        stored = (await db.execute(select(LabFile.stored_path))).scalar_one()
    problems = (await client.get(f"{API}/coverage", headers=analyst)).json()["problems"]
    assert [p["check"] for p in problems] == ["mismatch"] and problems[0]["company"] == "شرکت ب"

    response = await client.patch(f"{API}/files/{item['id']}", json={"company": "شرکت ج", "period_start": "2026-02-07",
                                                                     "period_end": "2026-02-13"}, headers=analyst)
    assert response.status_code == 200 and response.json()["company"] == "شرکت ج"
    await _process(item["id"])
    assert (await client.get(f"{API}/files/{item['id']}", headers=analyst)).json()["period_start"] == "2026-02-07"

    assert (await client.delete(f"{API}/files/{item['id']}", headers=analyst)).status_code == 204
    async with async_session_factory() as db:
        for model in (LabFile, LabSheet, LabMachineUsage, LabContractorCost, LabProject):
            assert await db.scalar(select(func.count()).select_from(model)) == 0, model.__name__
    from pathlib import Path

    assert not Path(stored).exists()


async def test_bad_uploads_are_rejected_and_unreadable_files_are_marked_failed(client, lab):
    _, analyst, _, _ = await _people(client)
    assert (await _upload(client, analyst, "notes.txt", b"hello"))["status"] == "rejected"
    broken = await _upload(client, analyst, "broken.xlsx", b"not a workbook")
    await _process(broken["id"])
    detail = (await client.get(f"{API}/files/{broken['id']}", headers=analyst)).json()
    assert detail["status"] == "failed" and detail["error"] and detail["sheets"] == []
    bad = await client.post(f"{API}/files", files=[("files", ("a.xlsx", b"x"))], data={"period_start": "2026-01-03"}, headers=analyst)
    assert bad.status_code == 400


async def test_every_endpoint_refuses_the_wrong_caller_and_unknown_ids(client, lab):
    admin, analyst, viewer, outsider = await _people(client)
    missing = uuid.uuid4()
    reads = [("GET", "/status"), ("GET", "/companies"), ("GET", "/coverage"), ("GET", "/files"),
             ("GET", f"/files/{missing}"), ("GET", f"/sheets/{missing}/source"), ("GET", f"/sheets/{missing}/records")]
    writes = [("POST", "/files", {"files": [("files", ("a.xlsx", b"x"))]}), ("POST", "/files/import-volume-reports", {}),
              ("PATCH", f"/files/{missing}", {"json": {"company": "شرکت"}}), ("POST", f"/files/{missing}/reprocess", {}),
              ("DELETE", f"/files/{missing}", {})]
    for method, path in reads:
        assert (await client.request(method, API + path, headers=outsider)).status_code == 403, path
        assert (await client.request(method, API + path)).status_code in (401, 403), path
    for method, path, kwargs in writes:
        for headers in (outsider, viewer):
            assert (await client.request(method, API + path, headers=headers, **kwargs)).status_code == 403, (method, path)
    for path in (f"/files/{missing}", f"/sheets/{missing}/source", f"/sheets/{missing}/records"):
        assert (await client.get(API + path, headers=viewer)).status_code == 404, path
    for method, path, kwargs in writes[2:]:
        assert (await client.request(method, API + path, headers=analyst, **kwargs)).status_code == 404, (method, path)
    assert (await client.get(f"{API}/status", headers=viewer)).json() == {"enabled": True, "can_analyze": False}
    assert (await client.get(f"{API}/status", headers=analyst)).json()["can_analyze"] is True
    assert (await client.get(f"{API}/status", headers=admin)).json()["can_analyze"] is True  # super admin implicitly


async def _volume_report(tmp_path, client, admin) -> tuple[str, uuid.UUID]:
    """A volume report with one attached workbook, created directly in the database."""
    team_id = (await client.post("/api/v1/teams", json={"name": "t"}, headers=admin)).json()["id"]
    project_id = (await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": "p"}, headers=admin)).json()["id"]
    me = (await client.get("/api/v1/auth/me", headers=admin)).json()
    stored = tmp_path / "uploads" / "doc.xlsx"
    stored.parent.mkdir(parents=True, exist_ok=True)
    _workbook(stored, {"هزینه الف": expense_cells()})
    async with async_session_factory() as db:
        company = Company(name="شرکت گزارش", aliases=[])
        document = Document(filename="هفتگی.xlsx", file_path=str(stored), content_type="application/vnd.ms-excel",
                            status=DocumentStatus.READY, content_hash="h", project_id=uuid.UUID(project_id),
                            uploaded_by=uuid.UUID(me["id"]))
        db.add_all([company, document])
        await db.flush()
        report = Report(project_id=uuid.UUID(project_id), title="r", period_type=PeriodType.WEEK, period_start=date(2026, 11, 23),
                        period_end=date(2026, 11, 29), period_label="x", created_by=uuid.UUID(me["id"]))
        db.add(report)
        await db.flush()
        db.add(ReportFile(report_id=report.id, document_id=document.id, filename="هفتگی.xlsx", content_hash="h", company_id=company.id))
        await db.commit()
        return project_id, report.id


async def test_files_of_volume_reports_are_imported_once_and_left_untouched(client, tmp_path, lab):
    admin, analyst, _, _ = await _people(client)
    _, report_id = await _volume_report(tmp_path, client, admin)

    first = (await client.post(f"{API}/files/import-volume-reports", headers=analyst)).json()
    assert first == {"queued": 1, "existing": 0, "skipped": 0}
    await _process(lab[0])
    again = (await client.post(f"{API}/files/import-volume-reports", headers=analyst)).json()
    assert again == {"queued": 0, "existing": 1, "skipped": 0}

    item = (await client.get(f"{API}/files", headers=analyst)).json()["items"][0]
    assert (item["source"], item["company"]) == ("volume_report", "شرکت گزارش")
    # The titles name a period, so they win over the report's dates (kept only as a fallback).
    assert item["period_start"] == "2026-11-16"
    async with async_session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(ReportFile)) == 1
        assert (await db.get(Report, report_id)).status.value == "draft"


async def test_the_hook_is_silent_when_off_and_never_raises(monkeypatch, lab):
    report_id = uuid.uuid4()
    hooks.report_files_attached(report_id)
    assert lab == [("report", report_id)]
    monkeypatch.setattr(queue, "enqueue_report_import", lambda *a: (_ for _ in ()).throw(ConnectionError("redis down")))
    hooks.report_files_attached(report_id)  # logged, not raised
    monkeypatch.setattr(get_settings(), "data_lab_enabled", False)
    monkeypatch.setattr(queue, "enqueue_report_import", lambda *a: pytest.fail("queued while the lab is off"))
    hooks.report_files_attached(report_id)


async def test_attaching_files_to_a_volume_report_tells_the_lab(client, tmp_path, lab):
    admin, _, _, _ = await _people(client)
    _, report_id = await _volume_report(tmp_path, client, admin)
    async with async_session_factory() as db:
        report = await db.get(Report, report_id)
        await volume_service.add_files(db, report, [])
        await volume_service.set_files(db, report, [])
    assert lab == [("report", report_id), ("report", report_id)]


def test_the_lab_is_off_by_default():
    assert Settings.model_fields["data_lab_enabled"].default is False
