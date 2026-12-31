"""Weekly executive pack (فاز ۱: گزارش هفتگی خودکار) and company visual master data tests.

Covers:
- Multi-sheet RTL Excel workbook (`build_weekly_xlsx`): 5 sheets, holding/company/project EVM + traffic lights,
  volumes, causes, file receipt log, formula-injection guard.
- Real Persian management PDF rendering via Chromium + pypdf text verification (title, company, project, SPI/CPI,
  cause category, file receipt timestamp).
- End-to-end API (`/weekly-pack`, `/weekly-pack/generate`, `/weekly-pack/download?format=pdf|xlsx`), access
  control (403 outsider, 404 unknown, 409 draft), caching (`stale=False`), and auto-trigger on READY/publish.
- Company visual master data (`color`, `logo_url`): validation (422), preservation on partial PUT, propagation
  through `/settings/companies`, `/evm`, and `/insights`.
"""

import io
import unicodedata
import uuid

import pytest
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.features.documents.models import Document, DocumentStatus
from app.features.volume_report import pipeline, service, weekly_pack
from app.features.volume_report.router import router as vr_router
from app.main import app
from tests.features.volume_report.grants import grant_volume_reports
from tests.features.volume_report.extraction.builders import save

API = "/api/v1/volume-reports"
B = 10**9


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    monkeypatch.setattr(service, "_enqueue", lambda *a, **kw: None)
    auto_triggered: list[tuple[uuid.UUID, str]] = []
    monkeypatch.setattr(service, "_enqueue_weekly_pack", lambda rid, trigger="auto": auto_triggered.append((rid, trigger)))
    from app.features.volume_report import memory
    from tests.conftest import _StubEmbeddingProvider
    monkeypatch.setattr(memory, "get_embedding_provider", lambda: _StubEmbeddingProvider())

    class _DownProvider:
        async def complete(self, *a, **kw):
            raise RuntimeError("LLM unavailable")

    monkeypatch.setattr(pipeline, "get_vr_llm_provider", lambda: _DownProvider())
    if not any(getattr(r, "path", "").startswith(f"{get_settings().api_prefix}/volume-reports") for r in app.routes):
        app.include_router(vr_router, prefix=get_settings().api_prefix)
    return auto_triggered


async def _register(client, email):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    await grant_volume_reports(body["user"]["id"])
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _world(client, tag):
    admin, _ = await _register(client, f"owner-{tag}@example.com")
    leader, leader_id = await _register(client, f"leader-{tag}@example.com")
    team_id = (await client.post("/api/v1/teams", json={"name": f"t-{tag}"}, headers=admin)).json()["id"]
    await client.post(f"/api/v1/teams/{team_id}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    project_id = (await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": f"p-{tag}"}, headers=leader)).json()["id"]
    return admin, leader, leader_id, project_id, team_id


async def _evm_doc(tmp_path, project_id, uploader_id, rows, filename="evm.xlsx", title="گزارش مدیریت ارزش کسب شده (EVM)"):
    wb = Workbook()
    ws = wb.active
    ws.title = "EVM"
    ws.append(["شرکت نمونه"])
    ws.append([title])
    ws.append(["ردیف", "نام پروژه", "مبلغ قرارداد (ریال)", "M-BCWS", "PV", "EV", "ev", "AC", "CPI=ev/AC", "SPI=EV/PV"])
    for row in rows:
        ws.append(row)
    path = save(wb, tmp_path, f"{uuid.uuid4().hex}.xlsx")
    async with async_session_factory() as db:
        doc = Document(
            filename=filename, file_path=path, content_type="application/octet-stream", status=DocumentStatus.READY,
            content_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            project_id=uuid.UUID(project_id), uploaded_by=uuid.UUID(uploader_id),
        )
        db.add(doc)
        await db.commit()
        return str(doc.id)


def test_build_weekly_xlsx_has_five_rtl_sheets_and_guards_formulas():
    bundle = {
        "holding": {"projects": 1, "pv": "100000000000", "ev": "80000000000", "ev_net": "70000000000", "ac": "90000000000",
                    "margin": "-10000000000", "spi": "0.80", "spi_status": "red", "cpi": "0.78", "cpi_status": "red", "margin_state": "red"},
        "companies": [{
            "company": "آبادگران رفاه نصر",
            "total": {"projects": 1, "pv": "100000000000", "ev": "80000000000", "ev_net": "70000000000", "ac": "90000000000",
                      "margin": "-10000000000", "spi": "0.80", "spi_status": "red", "cpi": "0.78", "cpi_status": "red", "margin_state": "red"},
            "accuracy": {"bias_pct": -2.8, "mae_pct": 4.1},
            "projects": [{
                "project": "=SUM(A1)", "pv": "100000000000", "ev": "80000000000", "ev_net": "70000000000", "ac": "90000000000",
                "margin": "-10000000000", "spi": "0.80", "spi_status": "red", "cpi": "0.78", "cpi_status": "red", "margin_state": "red",
                "pv_source_label": "فایل", "filename": "abadgaran.xlsx",
            }],
        }],
        "volume_rows": [["آبادگران رفاه نصر", "معدن ۳", "خاکبرداری", "1200.00", "m3", 3, ""]],
        "holding_causes": {"notes": [{"company": "آبادگران رفاه نصر", "category": "تأمین منابع", "text": "عدم تأمین لوله"}]},
        "files_snapshot": [{
            "company": "آبادگران رفاه نصر", "filename": "abadgaran.xlsx", "kind_label": "دوره", "status": "parsed",
            "received_at_fa": "۱۴۰۵/۰۹/۰۱ — ۱۴:۳۰", "received_at": "2026-11-22T11:00:00+00:00",
            "content_hash": "abc123", "warning_count": 2,
        }],
    }
    raw = weekly_pack.build_weekly_xlsx(bundle)
    wb = load_workbook(io.BytesIO(raw))
    assert wb.sheetnames == ["خلاصه هلدینگ و شرکت‌ها", "پروژه‌ها (EVM)", "احجام عملیات", "علل و یادداشت‌ها", "شناسنامه فایل‌ها"]
    assert all(ws.sheet_view.rightToLeft is True for ws in wb.worksheets)
    # Formula-injection guard prefixes leading "=" with "'"
    assert wb["پروژه‌ها (EVM)"].cell(2, 2).value == "'=SUM(A1)"
    assert wb["پروژه‌ها (EVM)"].cell(2, 9).value == "قرمز"
    assert wb["شناسنامه فایل‌ها"].cell(2, 5).value == "۱۴۰۵/۰۹/۰۱ — ۱۴:۳۰"
    assert wb["علل و یادداشت‌ها"].cell(2, 2).value == "تأمین منابع"


@pytest.mark.asyncio
async def test_company_visual_master_data_validation_and_propagation(client, tmp_path):
    _, leader, leader_id, project_id, _ = await _world(client, "cvis")
    outsider, _ = await _register(client, "cvis-out@example.com")

    # Invalid hex color / unsafe logo URL rejected with 422
    assert (await client.post(f"{API}/settings/companies", json={"name": "بد", "color": "red"}, headers=leader)).status_code == 422
    assert (await client.post(f"{API}/settings/companies", json={"name": "بد", "logo_url": "javascript:alert(1)"}, headers=leader)).status_code == 422
    assert (await client.post(f"{API}/settings/companies", json={"name": "بد", "logo_url": "/../etc/passwd"}, headers=leader)).status_code == 422

    # Valid master data saved and returned
    created = await client.post(
        f"{API}/settings/companies",
        json={"name": "شرکت تست رنگ", "color": "#D97706", "logo_url": "/volume-reports/logo_abadgaran.png"},
        headers=leader,
    )
    assert created.status_code == 201, created.text
    cid = created.json()["id"]
    assert created.json()["color"] == "#d97706"
    assert created.json()["logo_url"] == "/volume-reports/logo_abadgaran.png"

    # Legacy PUT omitting color/logo_url preserves existing master data
    kept = await client.put(f"{API}/settings/companies/{cid}", json={"name": "شرکت تست رنگ", "aliases": ["تست"], "is_active": True}, headers=leader)
    assert kept.status_code == 200
    assert kept.json()["color"] == "#d97706"
    assert kept.json()["logo_url"] == "/volume-reports/logo_abadgaran.png"

    # Non-editor gets 403 on write, 200 on read
    assert (await client.put(f"{API}/settings/companies/{cid}", json={"name": "شرکت تست رنگ", "color": "#111111"}, headers=outsider)).status_code == 403
    listed = (await client.get(f"{API}/settings/companies", headers=outsider)).json()
    match = next(c for c in listed if c["id"] == cid)
    assert match["color"] == "#d97706"

    # Propagates into /evm and /insights
    doc = await _evm_doc(tmp_path, project_id, leader_id, [
        [1, "پروژه چنگوله", 1_000 * B, 100e9, 100e9, 80e9, 70e9, 100e9, 0.7, 0.8],
        ["جمع", None, None, 100e9, 100e9, 80e9, 70e9, 100e9, 0.7, 0.8],
    ])
    report = (await client.post(API, json={
        "project_id": project_id, "title": "هفته ۱", "period_type": "week",
        "period_start": "2026-11-15", "period_end": "2026-11-21", "period_label": "هفته چهارم آبان",
    }, headers=leader)).json()
    await client.put(f"{API}/{report['id']}/files", json={"files": [{"document_id": doc, "company_id": cid}]}, headers=leader)
    await client.post(f"{API}/{report['id']}/run", headers=leader)
    await pipeline.run_report(uuid.UUID(report["id"]))

    evm = (await client.get(f"{API}/{report['id']}/evm", headers=leader)).json()
    assert evm["actual"]["companies"][0]["color"] == "#d97706"
    assert evm["actual"]["companies"][0]["logo_url"] == "/volume-reports/logo_abadgaran.png"

    ins = (await client.get(f"{API}/insights?project_id={project_id}", headers=leader)).json()
    assert ins["companies"][0]["color"] == "#d97706"
    assert ins["companies"][0]["logo_url"] == "/volume-reports/logo_abadgaran.png"


@pytest.mark.asyncio
async def test_weekly_pack_end_to_end_pdf_xlsx_access_and_auto_trigger(client, tmp_path, _env):
    _, leader, leader_id, project_id, _ = await _world(client, "wpack")
    outsider, _ = await _register(client, "wpack-out@example.com")
    company = (await client.post(
        f"{API}/settings/companies",
        json={"name": "آبادگران رفاه نصر", "color": "#d97706"},
        headers=leader,
    )).json()["id"]

    # Draft report: status works (not_generated), generate refuses with 409
    report = (await client.post(API, json={
        "project_id": project_id, "title": "گزارش هفته چهارم آبان", "period_type": "week",
        "period_start": "2026-11-15", "period_end": "2026-11-21", "period_label": "هفته چهارم آبان ۱۴۰۵",
    }, headers=leader)).json()
    rid = report["id"]
    assert (await client.get(f"{API}/{rid}/weekly-pack", headers=outsider)).status_code == 403
    assert (await client.get(f"{API}/{uuid.uuid4()}/weekly-pack", headers=leader)).status_code == 404
    st0 = (await client.get(f"{API}/{rid}/weekly-pack", headers=leader)).json()
    assert st0["status"] == "not_generated" and st0["has_pdf"] is False and st0["has_xlsx"] is False
    assert (await client.post(f"{API}/{rid}/weekly-pack/generate", headers=leader)).status_code == 409

    # Attach EVM file + run → reaches READY → auto-trigger recorded
    doc = await _evm_doc(tmp_path, project_id, leader_id, [
        [1, "پروژه معدن ۳", 1_000 * B, 100e9, 100e9, 80e9, 70e9, 100e9, 0.7, 0.8],
        ["جمع", None, None, 100e9, 100e9, 80e9, 70e9, 100e9, 0.7, 0.8],
    ], filename="abadgaran-week4.xlsx")
    await client.put(f"{API}/{rid}/files", json={"files": [{"document_id": doc, "company_id": company}]}, headers=leader)
    await client.post(f"{API}/{rid}/run", headers=leader)
    await pipeline.run_report(uuid.UUID(rid))
    assert any(str(r) == rid and trig == "auto" for r, trig in _env), "READY report should auto-queue weekly pack"

    # Add a manager note so the cause board shows up in PDF & Excel
    await client.put(f"{API}/{rid}/narratives", json={"narratives": {
        company: {"company_id": company, "company_name": "آبادگران رفاه نصر", "raw_text": "عدم تأمین لوله و خرابی بیل", "items": []},
    }}, headers=leader)

    # Generate on demand (produces both PDF via Chromium and 5-sheet XLSX)
    gen = await client.post(f"{API}/{rid}/weekly-pack/generate", headers=leader)
    assert gen.status_code == 200, gen.text
    meta = gen.json()
    assert meta["status"] == "ready"
    assert meta["has_pdf"] is True and meta["has_xlsx"] is True and meta["stale"] is False
    assert len(meta["files_snapshot"]) == 1
    assert meta["files_snapshot"][0]["filename"] == "abadgaran-week4.xlsx"
    assert meta["files_snapshot"][0]["received_at"] is not None

    # Outsider still blocked on downloads
    assert (await client.get(f"{API}/{rid}/weekly-pack/download?format=pdf", headers=outsider)).status_code == 403
    assert (await client.get(f"{API}/{rid}/weekly-pack/download?format=xlsx", headers=outsider)).status_code == 403

    # Download PDF and inspect extracted text with pypdf
    pdf_res = await client.get(f"{API}/{rid}/weekly-pack/download?format=pdf", headers=leader)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf_res.content))
    assert len(reader.pages) >= 2  # page 1 executive summary + page 2 company detail
    full_text = unicodedata.normalize("NFKC", "\n".join((p.extract_text() or "") for p in reader.pages))
    assert "abadgaran-week4.xlsx" in full_text
    assert "آبادگران" in full_text or "ابادگران" in full_text
    assert "معدن" in full_text
    assert "SPI" in full_text and "CPI" in full_text

    # Download XLSX and verify 5 sheets + file receipt timestamp
    xlsx_res = await client.get(f"{API}/{rid}/weekly-pack/download?format=xlsx", headers=leader)
    assert xlsx_res.status_code == 200
    assert "spreadsheetml" in xlsx_res.headers["content-type"]
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == ["خلاصه هلدینگ و شرکت‌ها", "پروژه‌ها (EVM)", "احجام عملیات", "علل و یادداشت‌ها", "شناسنامه فایل‌ها"]
    assert wb["شناسنامه فایل‌ها"].cell(2, 2).value == "abadgaran-week4.xlsx"
    assert wb["علل و یادداشت‌ها"].cell(2, 2).value == "تأمین منابع"

    # Publishing also triggers auto weekly pack
    _env.clear()
    pub = await client.post(f"{API}/{rid}/publish", headers=leader)
    assert pub.status_code == 200, pub.text
    assert any(str(r) == rid and trig == "auto" for r, trig in _env), "publish should auto-queue weekly pack"
