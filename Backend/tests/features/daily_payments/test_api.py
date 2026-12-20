"""API flow with a stubbed Rahkaran reader: upload → preview → fix → run → export + access rules."""

import io
import json
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app.core.config import get_settings
from app.features.daily_payments import rahkaran
from tests.features.daily_payments.conftest import make_super_admin_and_user, register
from tests.features.daily_payments.test_export import SAMPLE_HEADER

FIXTURE = Path(__file__).parent / "fixtures" / "Book1000.xlsx"
SHEBA = "IR120570000000123456789012"
PREFIX = "/api/v1/daily-payments"


def _candidates() -> list[rahkaran.DlCandidate]:
    names = [
        ("251001", "عباس جهاندار ملک آبادی"),
        ("251002", "جواد آرین خواه"),
        ("251003", "محمدحسین یزدی"),
        ("251004", "هادی کریمی"),
        ("251005", "منصور لطفعلی زاده"),
        ("251006", "حمید سهرابی پور"),
        ("251007", "محمدرضا زمانی"),
        ("251008", "محمد مهدی ولی نژاد"),
        ("251009", "میثم زیدآبادی"),
        ("251010", "سعید غفاری"),  # token swap of «غفاری-سعید» → single fuzzy candidate
        ("251011", "حسن شجاعی"),
        ("251012", "کریم کریمی"),
        ("251013", "عظیم زیدآبادی"),
        ("661001", "شرکت پهنه آسمان نصر"),
        ("661002", "شرکت بیستون راه ماشین"),
        ("661003", "شرکت تولید سیمان سپهر"),  # LLM suggestion target for the tax row
    ]
    return [rahkaran.DlCandidate(code, name) for code, name in names]


@pytest.fixture
def rahkaran_stub(monkeypatch):
    """No test touches SQL Server: reader methods are stubbed; bulk reads keyed by dl_code."""
    store: dict = {"balances": {}, "descriptions": {}}

    async def candidates(self):
        return _candidates()

    async def balances_many(self, dl_codes, target_codes):
        return {code: store["balances"].get(code, {}) for code in dl_codes}

    async def sheba_texts_many(self, dl_codes, limit=5):
        return {code: store["descriptions"].get(code, []) for code in dl_codes}

    async def project_centers(self):
        return []

    async def tanhoh_codes(self):
        return set()  # offline default: no tanhoh custodians (tests opt in explicitly)

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates)
    monkeypatch.setattr(rahkaran.RahkaranReader, "balances_many", balances_many)
    monkeypatch.setattr(rahkaran.RahkaranReader, "sheba_texts_many", sheba_texts_many)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_centers", project_centers)
    return store


async def _wait_job(client, headers, batch_id, timeout=30.0):
    """Polls the job endpoint until the background preview/run finishes (like the real UI does)."""
    import asyncio

    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        state = (await client.get(f"{PREFIX}/{batch_id}/job", headers=headers)).json()
        if state.get("job_state") in ("done", "failed", "cancelled"):
            return state
        await asyncio.sleep(0.2)
    raise TimeoutError("job did not finish in time")


async def _start_and_wait(client, headers, batch_id, kind):
    response = await client.post(f"{PREFIX}/{batch_id}/{kind}", headers=headers)
    assert response.status_code == 202, response.text
    return await _wait_job(client, headers, batch_id)


async def _upload(client, headers, data: bytes | None = None, filename="Book1000.xlsx"):
    return await client.post(
        PREFIX,
        files={"file": (filename, data if data is not None else FIXTURE.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )


async def _upload_and_preview(client, headers, rahkaran_stub):
    response = await _upload(client, headers)
    assert response.status_code == 201, response.text
    batch = response.json()
    state = await _start_and_wait(client, headers, batch["id"], "preview")
    assert state["job_state"] == "done", state
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=headers)).json()
    return batch, detail


# ------------------------------------------------------------------- feature switch (DoD #1)

def _route_paths(flag: str | None) -> list[str]:
    env = dict(os.environ)
    env.pop("DAILY_PAYMENTS_ENABLED", None)
    if flag is not None:
        env["DAILY_PAYMENTS_ENABLED"] = flag
    code = "import json; from app.main import app; print(json.dumps([getattr(r, 'path', '') for r in app.routes]))"
    repo_root = Path(__file__).parents[3]
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120, cwd=repo_root)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_router_mounting_switch():
    """Flag off = the module does not exist in the app at all; flag on mounts it (DoD: no router without flag).
    Prefix match, not substring: `/admin/users/{id}/daily-payments-access` legitimately contains «daily-payments»."""
    settings = get_settings()
    assert settings.daily_payments_enabled is False
    module_prefix = f"{settings.api_prefix}/daily-payments"

    assert not any(path.startswith(module_prefix) for path in _route_paths(None))
    assert any(path.startswith(f"{module_prefix}/settings/project-codes") for path in _route_paths("true"))


# ------------------------------------------------------------------- upload + listing

@pytest.mark.asyncio
async def test_upload_requires_daily_payments_access(client):
    ((root, _), (plain, plain_id)) = await make_super_admin_and_user(client)
    response = await _upload(client, plain)
    assert response.status_code == 403
    # Accounting access is NOT enough any more: the flag is fully independent.
    grant = await client.put(f"/api/v1/admin/users/{plain_id}/accounting-access", json={"enabled": True}, headers=root)
    assert grant.status_code == 200, grant.text
    assert (await _upload(client, plain)).status_code == 403
    # The dedicated flag opens the module.
    grant = await client.put(f"/api/v1/admin/users/{plain_id}/daily-payments-access", json={"enabled": True}, headers=root)
    assert grant.status_code == 200, grant.text
    assert (await _upload(client, plain)).status_code == 201
    response = await _upload(client, root)
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_upload_parses_fixture_and_lists(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    detail = (await _upload(client, root)).json()
    assert detail["status"] == "draft"
    assert detail["row_count"] == 18
    assert detail["line_count"] == 0
    assert detail["warnings"] == []
    assert Decimal(detail["input_total"]) == Decimal("89975806320")
    first = detail["rows"][0]
    assert first["raw_name"] == "عباس جهاندار ملک آبادی"
    assert first["voucher_date"] == "1405/07/20"
    assert first["project_code"] == "661279"  # lazy-seeded from codes.txt

    page = (await client.get(PREFIX, headers=root)).json()
    assert page["total"] == 1 and page["items"][0]["id"] == detail["id"]


@pytest.mark.asyncio
async def test_duplicate_upload_warns_but_succeeds(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    first = await _upload(client, root)
    assert first.status_code == 201
    second = (await _upload(client, root)).json()
    codes = [w["code"] for w in second["warnings"]]
    assert codes == ["duplicate_upload"]


@pytest.mark.asyncio
async def test_invalid_file_is_400(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    response = await _upload(client, root, data=b"definitely not excel", filename="broken.xlsx")
    assert response.status_code == 400


# ------------------------------------------------------------------- project codes

@pytest.mark.asyncio
async def test_project_codes_seed_create_update(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    codes = (await client.get(f"{PREFIX}/settings/project-codes", headers=root)).json()
    assert {c["project_name_norm"]: c["code"] for c in codes}["چنگوله"] == "661279"

    created = await client.post(
        f"{PREFIX}/settings/project-codes",
        json={"project_name": "پروژه جدید", "code": "661999"},
        headers=root,
    )
    assert created.status_code == 201
    duplicate = await client.post(
        f"{PREFIX}/settings/project-codes",
        json={"project_name": "پروژه  جدید", "code": "661998"},  # same normalized name
        headers=root,
    )
    assert duplicate.status_code == 409

    updated = await client.put(
        f"{PREFIX}/settings/project-codes/{created.json()['id']}", json={"enabled": False}, headers=root
    )
    assert updated.json()["enabled"] is False


# ------------------------------------------------------------------- preview (matching ladder)

@pytest.mark.asyncio
async def test_preview_exact_fuzzy_and_unmatched(client, rahkaran_stub):
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, preview = await _upload_and_preview(client, root, rahkaran_stub)
    rows = {r["raw_name"]: r for r in preview["rows"]}

    assert rows["عباس جهاندار ملک آبادی"]["level4_code"] == "251001"
    assert rows["عباس جهاندار ملک آبادی"]["match_source"] == "exact"
    assert rows["عباس جهاندار ملک آبادی"]["confirmed"] is True

    fuzzy = rows["غفاری-سعید"]
    assert fuzzy["level4_code"] == "251010" and fuzzy["match_source"] == "fuzzy"
    assert "fuzzy_match" in fuzzy["flags"] and fuzzy["confirmed"] is False

    unmatched = rows["مالیات خرید سیمان"]
    assert unmatched["level4_code"] is None and "person_unmatched" in unmatched["flags"]

    company = rows["شرکت پهنه آسمان نصر"]
    assert company["level4_code"] == "661001"  # companies ride the same path (R8)


@pytest.mark.asyncio
async def test_preview_llm_suggestion_stored_not_applied(client, rahkaran_stub, monkeypatch):
    class _Scripted:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            return {"content": "شرکت تولید سیمان سپهر", "tool_calls": [],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _Scripted())
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, preview = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in preview["rows"] if r["raw_name"] == "مالیات خرید سیمان")
    assert row["suggested_level4_code"] == "661003"
    assert row["suggested_name"] == "شرکت تولید سیمان سپهر"
    assert row["level4_code"] is None  # proposal only — never auto-applied
    assert "llm_match" in row["flags"] and "person_unmatched" in row["flags"]


@pytest.mark.asyncio
async def test_llm_usage_is_metered_to_the_batch_creator(client, rahkaran_stub, monkeypatch, db_session):
    """Model assists run inside `usage_scope(creator, "dp")`: recorded on `llm_usage` and counted in `tokens_used`."""
    from sqlalchemy import select

    from app.core.database import async_session_factory
    from app.features.usage import pricing
    from app.features.usage.models import LlmUsage
    from app.features.usage.service import record_usage

    class _Metered:
        """Stands in for the real provider, whose meter hook records every call."""

        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            await record_usage("dp-unknown-model", 1200, 300)  # unpriced model → cost 0, tokens still counted
            return {"content": "شرکت تولید سیمان سپهر", "tool_calls": [],
                    "usage": {"prompt_tokens": 1200, "completion_tokens": 300}}

    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _Metered())
    pricing.invalidate_cache()
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)

    async with async_session_factory() as db:
        usages = (await db.execute(select(LlmUsage).where(LlmUsage.purpose == "dp"))).scalars().all()
    assert len(usages) >= 1
    assert all(usage.prompt_tokens == 1200 and usage.completion_tokens == 300 for usage in usages)
    assert all(usage.counts_toward_quota for usage in usages)


@pytest.mark.asyncio
async def test_job_start_is_blocked_past_quota(client, rahkaran_stub):
    """A creator past their token limit gets 429 on preview/run start (like chat)."""
    from uuid import UUID

    from app.features.usage.service import record_usage, usage_scope

    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)
    batch = (await _upload(client, root)).json()
    # Grant the plain user the flag, then push them past a tight limit.
    await client.put(f"/api/v1/admin/users/{plain_id}/daily-payments-access", json={"enabled": True}, headers=root)
    limit = await client.put(f"/api/v1/admin/users/{plain_id}/token-limit", json={"limit": 1}, headers=root)
    assert limit.status_code == 200, limit.text
    with usage_scope(plain_id, "chat"):
        await record_usage("m", 10, 0)  # tokens_used = 10 >= 1 → exhausted

    blocked = await client.post(f"{PREFIX}/{batch['id']}/preview", headers=plain)
    assert blocked.status_code == 429, blocked.text
    # The owner here is a super admin — never limited.
    assert (await client.post(f"{PREFIX}/{batch['id']}/preview", headers=root)).status_code == 202


@pytest.mark.asyncio
async def test_manual_fixes_survive_re_preview(client, rahkaran_stub):
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, preview = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in preview["rows"] if r["raw_name"] == "مالیات خرید سیمان")

    manual = await client.put(
        f"{PREFIX}/{batch['id']}/rows/{row['id']}",
        json={"level4_code": "661099", "matched_name": "سیمان کارتن", "sheba": f" {SHEBA} "},
        headers=root,
    )
    assert manual.status_code == 200, manual.text
    body = manual.json()
    assert body["level4_code"] == "661099" and body["match_source"] == "manual"
    assert body["sheba"] == SHEBA and body["confirmed"] is True

    invalid = await client.put(
        f"{PREFIX}/{batch['id']}/rows/{row['id']}", json={"sheba": "IR12"}, headers=root
    )
    assert invalid.status_code == 400

    await _start_and_wait(client, root, batch["id"], "preview")
    re_preview = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    again = next(r for r in re_preview["rows"] if r["raw_name"] == "مالیات خرید سیمان")
    assert again["level4_code"] == "661099" and again["match_source"] == "manual"


@pytest.mark.asyncio
async def test_accept_llm_suggestion(client, rahkaran_stub, monkeypatch):
    class _Scripted:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            return {"content": "شرکت تولید سیمان سپهر", "tool_calls": [],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _Scripted())
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, preview = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in preview["rows"] if r["raw_name"] == "مالیات خرید سیمان")

    accepted = (
        await client.put(f"{PREFIX}/{batch['id']}/rows/{row['id']}", json={"accept_suggestion": True}, headers=root)
    ).json()
    assert accepted["level4_code"] == "661003" and accepted["match_source"] == "llm"
    assert accepted["suggested_level4_code"] is None and accepted["confirmed"] is True


@pytest.mark.asyncio
async def test_alias_saved_and_applied_on_re_preview(client, rahkaran_stub):
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, preview = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in preview["rows"] if r["raw_name"] == "رضاخانی-شمس الدینی")
    assert row["level4_code"] is None

    alias = await client.post(
        f"{PREFIX}/{batch['id']}/aliases",
        json={"alias": "رضاخانی-شمس الدینی", "level4_code": "251099", "person_name": "رضاخانی شمس الدینی"},
        headers=root,
    )
    assert alias.status_code == 201 and alias.json()["alias_norm"] == "رضاخانی شمس الدینی"

    await _start_and_wait(client, root, batch["id"], "preview")
    re_preview = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    again = next(r for r in re_preview["rows"] if r["raw_name"] == "رضاخانی-شمس الدینی")
    assert (again["level4_code"], again["match_source"], again["confirmed"]) == ("251099", "alias", True)


# ------------------------------------------------------------------- run (decision + sheba)

@pytest.mark.asyncio
async def test_run_decision_rules_flags_and_sheba(client, rahkaran_stub):
    stub = rahkaran_stub
    stub["balances"] = {
        "251001": {"211238": rahkaran.MoeinBalance("211238", Decimal("8000000"), Decimal("3000000"), Decimal("5000000"))},
        # 251002: all zero → default moein
        "661002": {
            "211001": rahkaran.MoeinBalance("211001", Decimal("2000000"), Decimal("10000000"), Decimal("-8000000")),
            "211002": rahkaran.MoeinBalance("211002", Decimal("80000000"), Decimal("0"), Decimal("80000000")),
        },  # exceptional multi-balance → largest wins + flag
    }
    stub["descriptions"] = {
        "251001": [f"حساب صورت وضعیت شماره شبا {SHEBA} جهاندار"],
        "251002": ["خرید ابزارآلات بدون شبا"],
    }

    ((root, _), _) = await make_super_admin_and_user(client)
    batch, preview = await _upload_and_preview(client, root, stub)
    state = await _start_and_wait(client, root, batch["id"], "run")
    assert state["job_state"] == "done", state
    assert state["status"] == "ready"
    result = state["last_run"]
    assert result["line_count"] == 18
    assert result["totals_match"] is True
    assert Decimal(result["debit_total"]) == Decimal("89975806320")
    # The step log must tell the whole story (progressive UI): balances, sheba, decisions, per-row lines.
    assert state["events"], "job produced no events"
    joined = " ".join(e["message"] for e in state["events"])
    assert "مانده‌های" in joined and "معین" in joined and "شبا" in joined

    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    lines = detail["lines"]
    assert [l["line_no"] for l in lines] == list(range(1, 19))  # continuous 1..n (R2)
    by_row = {l["row_id"]: l for l in lines}
    rows = {r["id"]: r for r in detail["rows"]}

    l = by_row[next(rid for rid, r in rows.items() if r["raw_name"] == "عباس جهاندار ملک آبادی")]
    assert l["moein_code"] == "211238" and l["level4_code"] == "251001" and l["level5_code"] == "661279"
    assert l["sheba"] == SHEBA
    assert "IR12-0570-0000-0012-3456-7890-12" in l["description"]  # R9 with dash-formatted sheba
    assert "نزد بانک (پاسارگاد)" in l["description"]  # bank name from digits 4–5 (57)
    assert l["flags"] == [] and l["decision_trace"]["rules_version"]

    l = by_row[next(rid for rid, r in rows.items() if r["raw_name"] == "جواد آرین خواه")]
    assert l["moein_code"] == "111904" and "sheba_missing" in l["flags"]  # R7 fallback + R10 flag

    l = by_row[next(rid for rid, r in rows.items() if r["raw_name"] == "شرکت بیستون راه ماشین")]
    assert l["moein_code"] == "211002" and "multi_moein_balance" in l["flags"]

    unmatched = by_row[next(rid for rid, r in rows.items() if r["raw_name"] == "مالیات خرید سیمان")]
    assert unmatched["moein_code"] == "111904"  # R6
    assert unmatched["level4_code"] is None
    assert "person_unmatched" in unmatched["flags"]

    bank_loan = by_row[next(rid for rid, r in rows.items() if r["raw_name"] == "تسهیلات بانک ملت آخرین قسط")]
    # «تسهیلات» is not in the project mapping → empty level 5 + warning only, the line is still produced (R5).
    assert bank_loan["level5_code"] is None
    assert "project_no_code" in bank_loan["flags"]

    batch_status = detail["status"]
    assert batch_status == "ready"


@pytest.mark.asyncio
async def test_run_twice_replaces_lines(client, rahkaran_stub):
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)
    assert (await _start_and_wait(client, root, batch["id"], "run"))["job_state"] == "done"
    assert (await _start_and_wait(client, root, batch["id"], "run"))["job_state"] == "done"
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    assert detail["line_count"] == 18  # rebuilt, not appended


# ------------------------------------------------------------------- export

@pytest.mark.asyncio
async def test_export_header_and_control_sums(client, rahkaran_stub):
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)
    assert (await client.get(f"{PREFIX}/{batch['id']}/export", headers=root)).status_code == 400  # nothing run yet

    await _start_and_wait(client, root, batch["id"], "run")
    response = await client.get(f"{PREFIX}/{batch['id']}/export", headers=root)
    assert response.status_code == 200
    assert response.headers["X-Line-Count"] == "18"
    assert Decimal(response.headers["X-Debit-Total"]) == Decimal("89975806320")
    assert response.headers["X-Totals-Match"] == "true"
    assert "rahkaran-voucher-dp-" in response.headers["Content-Disposition"]

    ws = openpyxl.load_workbook(io.BytesIO(response.content)).active
    assert [c.value for c in ws[1]] == SAMPLE_HEADER
    assert [ws.cell(row=r, column=SAMPLE_HEADER.index("ردیف قلم") + 1).value for r in range(2, 20)] == list(range(1, 19))
    debit_col = SAMPLE_HEADER.index("بدهکار") + 1
    total = sum(ws.cell(row=r, column=debit_col).value for r in range(2, 20))
    assert total == 89975806320  # == sum of the file's expense column (DoD #2)
    assert ws.sheet_view.rightToLeft is True


# ------------------------------------------------------------------- ownership / access

@pytest.mark.asyncio
async def test_batch_ownership_404_and_admin_access(client, rahkaran_stub):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)

    # Another user *without* daily-payments access → 403 at the router.
    assert (await client.get(f"{PREFIX}/{batch['id']}", headers=plain)).status_code == 403

    # Grant daily-payments access: now the same non-owner gets 404 (no existence leak).
    grant = await client.put(f"/api/v1/admin/users/{plain_id}/daily-payments-access", json={"enabled": True}, headers=root)
    assert grant.status_code == 200, grant.text
    assert (await client.get(f"{PREFIX}/{batch['id']}", headers=plain)).status_code == 404
    assert (await client.post(f"{PREFIX}/{batch['id']}/run", headers=plain)).status_code == 404

    # Admin sees everything; plain non-owner list shows nothing.
    assert (await client.get(PREFIX, headers=plain)).json()["total"] == 0
    assert (await client.get(PREFIX, headers=root)).json()["total"] == 1


@pytest.mark.asyncio
async def test_unknown_batch_is_404(client):
    ((root, _), _) = await make_super_admin_and_user(client)
    response = await client.get(f"{PREFIX}/00000000-0000-0000-0000-000000000000", headers=root)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_job_cancel_is_cooperative(client, rahkaran_stub, monkeypatch):
    """A slow job honouring cancel between steps: flag set mid-run → job_state cancelled + batch status cancelled."""
    import asyncio

    async def slow_descriptions(self, dl_codes, limit=5):
        await asyncio.sleep(2)  # window where the user hits cancel
        return {code: [] for code in dl_codes}

    monkeypatch.setattr(rahkaran.RahkaranReader, "sheba_texts_many", slow_descriptions)
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)

    response = await client.post(f"{PREFIX}/{batch['id']}/run", headers=root)
    assert response.status_code == 202
    await asyncio.sleep(0.6)  # let the job reach the slow step
    cancelled = await client.post(f"{PREFIX}/{batch['id']}/cancel", headers=root)
    assert cancelled.status_code == 200

    state = await _wait_job(client, root, batch["id"])
    assert state["job_state"] == "cancelled"
    assert state["cancel_requested"] is True
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    assert detail["status"] == "cancelled"
    assert detail["line_count"] == 0  # nothing half-written

    # A cancelled batch can be re-run.
    assert (await _start_and_wait(client, root, batch["id"], "run"))["job_state"] == "done"


@pytest.mark.asyncio
async def test_double_start_is_conflict(client, rahkaran_stub, monkeypatch):
    import asyncio

    async def slow_descriptions(self, dl_codes, limit=5):
        await asyncio.sleep(1.5)
        return {code: [] for code in dl_codes}

    monkeypatch.setattr(rahkaran.RahkaranReader, "sheba_texts_many", slow_descriptions)
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)
    first = await client.post(f"{PREFIX}/{batch['id']}/run", headers=root)
    assert first.status_code == 202
    second = await client.post(f"{PREFIX}/{batch['id']}/run", headers=root)
    assert second.status_code == 409
    await _wait_job(client, root, batch["id"])


@pytest.mark.asyncio
async def test_evidence_single_hit_auto_matches_with_flag(client, rahkaran_stub, monkeypatch):
    """Unique voucher evidence (counterparty whose vouchers mention the name) → auto match, flagged for confirmation."""
    async def evidence(name_raw):
        if "ولی نژاد" in name_raw:
            return [(rahkaran.DlCandidate("204597", "محمدمهدی ولی نژادعرب (پمپ انتقال بتن ولی نژاد عرب)"), 37)]
        return []

    monkeypatch.setattr(rahkaran, "evidence_search", evidence)
    # Real shape: the plain name is NOT in dl_accounts (only the longer «ولی نژادعرب» title) → ladder misses, evidence catches.
    async def candidates_without_plain_mohammad(self):
        return [c for c in _candidates() if c.dl_code != "251008"]

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates_without_plain_mohammad)
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, detail = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in detail["rows"] if r["raw_name"] == "محمد مهدی ولی نژاد")
    assert row["level4_code"] == "204597" and row["match_source"] == "evidence"
    assert row["confirmed"] is False and "evidence_match" in row["flags"]


@pytest.mark.asyncio
async def test_evidence_ambiguous_stays_for_user(client, rahkaran_stub, monkeypatch):
    """Two evidence-backed candidates (like the two real «حسن شجاعی» accounts) → never auto."""
    async def evidence(name_raw):
        if "شجاعی" in name_raw:
            return [
                (rahkaran.DlCandidate("202252", "حسن شجاعی(بارنامه)"), 3),
                (rahkaran.DlCandidate("204592", "حسن شجاعی (جرثقیل عدل)"), 2),
            ]
        return []

    monkeypatch.setattr(rahkaran, "evidence_search", evidence)
    # Remove the plain «حسن شجاعی» exact candidate: the real ambiguity is between the two descriptor titles.
    async def candidates_without_plain(self):
        return [c for c in _candidates() if c.dl_code != "251011"]

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates_without_plain)
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, detail = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in detail["rows"] if r["raw_name"] == "حسن شجاعی")
    assert row["level4_code"] is None and row["match_source"] == "unmatched"


@pytest.mark.asyncio
async def test_project_activity_disambiguates_ambiguous_candidate(client, rahkaran_stub, monkeypatch):
    """Two real «حسن شجاعی» accounts: the one with vouchers on THIS row's project wins (flagged, full name)."""
    async def candidates_two_shojaei(self):
        return [c for c in _candidates() if c.dl_code != "251011"] + [
            rahkaran.DlCandidate("202252", "حسن شجاعی(بارنامه)"),
            rahkaran.DlCandidate("204592", "حسن شجاعی (جرثقیل عدل)"),
        ]

    async def evidence_empty(name_raw):
        return []

    async def project_activity(self, dl_codes, contract_code):
        assert contract_code == "661285"  # زرند-سیریز
        return {"204592": {"hits": 2, "first_seen": "1405/06/31", "last_seen": "1405/06/31"}}

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates_two_shojaei)
    monkeypatch.setattr(rahkaran, "evidence_search", evidence_empty)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_activity", project_activity)
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, detail = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in detail["rows"] if r["raw_name"] == "حسن شجاعی")
    assert row["level4_code"] == "204592" and row["matched_name"] == "حسن شجاعی (جرثقیل عدل)"
    assert row["match_source"] == "project" and row["confirmed"] is False


@pytest.mark.asyncio
async def test_project_activity_ambiguous_stays_for_user(client, rahkaran_stub, monkeypatch):
    """Both candidates active on the project (or none) → stays unmatched with the counts in the log."""
    async def candidates_two_shojaei(self):
        return [c for c in _candidates() if c.dl_code != "251011"] + [
            rahkaran.DlCandidate("202252", "حسن شجاعی(بارنامه)"),
            rahkaran.DlCandidate("204592", "حسن شجاعی (جرثقیل عدل)"),
        ]

    async def evidence_empty(name_raw):
        return []

    async def project_activity(self, dl_codes, contract_code):
        return {code: {"hits": 5, "first_seen": "", "last_seen": ""} for code in dl_codes}

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates_two_shojaei)
    monkeypatch.setattr(rahkaran, "evidence_search", evidence_empty)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_activity", project_activity)
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, detail = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in detail["rows"] if r["raw_name"] == "حسن شجاعی")
    assert row["level4_code"] is None and "person_unmatched" in row["flags"]


def _build_single_row_sheet(project: str, name: str, amount: str = "500000") -> bytes:
    """One-row payment sheet (same G–K layout as the real files) for project-search tests."""
    import io

    import openpyxl as oxl

    wb = oxl.Workbook()
    ws = wb.active
    ws.append([])
    ws.append([None, None, None, None, None, None, "پروژه", "تاریخ", "شرح پرداختی", "واریزی", "هزینه"])
    ws.append([])
    ws.append([None, None, None, None, None, None, project, "1405/07/20", name, None, amount])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_run_alone_matches_and_builds_without_prior_preview(client, rahkaran_stub):
    """The single «اجرا» button: matching happens inside the run — no separate preview step needed."""
    ((root, _), _) = await make_super_admin_and_user(client)
    response = await _upload(client, root)
    assert response.status_code == 201
    batch = response.json()
    state = await _start_and_wait(client, root, batch["id"], "run")
    assert state["job_state"] == "done" and state["status"] == "ready"
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    assert detail["line_count"] == 18
    matched = [r for r in detail["rows"] if r["match_source"] in ("exact", "fuzzy", "evidence", "project")]
    assert len(matched) >= 13  # the real-data improvement, end to end (13+ auto-matches, no prior preview)
    assert next(r for r in detail["rows"] if r["raw_name"] == "عباس جهاندار ملک آبادی")["level4_code"] is not None


@pytest.mark.asyncio
async def test_unmapped_project_is_searched_and_persisted(client, rahkaran_stub, monkeypatch):
    """R5 search flow: unmapped project name → 66xxxx search → unique match used AND saved to the mapping."""
    async def centers(self):
        return [rahkaran.DlCandidate("661287", "احداث راه های ارتباطی و سایر زیر ساخت های سایت گردشگری طبیعی - باغی جگین")]

    monkeypatch.setattr(rahkaran.RahkaranReader, "project_centers", centers)
    ((root, _), _) = await make_super_admin_and_user(client)
    data = _build_single_row_sheet(project="سایت گردشگری طبیعی باغی جگین", name="شرکت بیستون راه ماشین")
    created = (await _upload(client, root, data=data, filename="one.xlsx")).json()
    state = await _start_and_wait(client, root, created["id"], "run")
    assert state["job_state"] == "done", state
    detail = (await client.get(f"{PREFIX}/{created['id']}", headers=root)).json()
    assert detail["lines"][0]["level5_code"] == "661287"
    codes = {c["project_name_norm"]: c["code"] for c in (await client.get(f"{PREFIX}/settings/project-codes", headers=root)).json()}
    assert codes["سایت گردشگری طبیعی باغی جگین"] == "661287"  # persisted for future uploads

    # A second run resolves the project straight from the mapping (no search needed) — same result.
    state2 = await _start_and_wait(client, root, created["id"], "run")
    assert state2["job_state"] == "done"
    detail2 = (await client.get(f"{PREFIX}/{created['id']}", headers=root)).json()
    assert detail2["lines"][0]["level5_code"] == "661287"


@pytest.mark.asyncio
async def test_unmapped_project_not_found_stays_empty(client, rahkaran_stub, monkeypatch):
    """«تسهیلات» is not a project — search finds nothing, level 5 stays empty with the flag (R5)."""
    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, rahkaran_stub)
    state = await _start_and_wait(client, root, batch["id"], "run")
    assert state["job_state"] == "done"
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    line = next(l for l in detail["lines"] if "تسهیلات" in l["description"])
    assert line["level5_code"] is None and "project_no_code" in line["flags"]


@pytest.mark.asyncio
async def test_joint_tanhoh_name_resolved_by_voucher_mentions(client, rahkaran_stub, monkeypatch):
    """The exact real-world case: «غفاری-سعید» string-matches the unrelated «غفاری مسعود» (edit ≤ 2)
    AND the true joint account «تنخواه-حسین غفاری-محمد سعید» (token coverage). Voucher-mention counts
    (4026 vs 0) break the tie in favour of the joint account."""
    async def candidates_ghoffari(self):
        base = [c for c in _candidates() if c.dl_code != "251010"]
        return base + [
            rahkaran.DlCandidate("250419", "غفاری مسعود"),
            rahkaran.DlCandidate("201967", "تنخواه-حسین غفاری-محمد سعید"),
        ]

    async def evidence(name_raw):
        if "غفاری" in name_raw and "سعید" in name_norm_of(name_raw):
            return [
                (rahkaran.DlCandidate("250419", "غفاری مسعود"), 2),
                (rahkaran.DlCandidate("201967", "تنخواه-حسین غفاری-محمد سعید"), 4026),
            ]
        return []

    def name_norm_of(raw):
        from app.core.text_normalization import norm_key
        return norm_key(raw)

    monkeypatch.setattr(rahkaran.RahkaranReader, "candidates", candidates_ghoffari)
    monkeypatch.setattr(rahkaran, "evidence_search", evidence)
    ((root, _), _) = await make_super_admin_and_user(client)
    _batch, detail = await _upload_and_preview(client, root, rahkaran_stub)
    row = next(r for r in detail["rows"] if r["raw_name"] == "غفاری-سعید")
    # Both candidates pass string signals → ambiguous pool → voucher counts pick the joint account.
    assert row["level4_code"] == "201967" and row["matched_name"] == "تنخواه-حسین غفاری-محمد سعید"
    assert row["match_source"] == "evidence" and row["confirmed"] is False


@pytest.mark.asyncio
async def test_tanhoh_holder_books_on_tanhoh_moein(client, rahkaran_stub, monkeypatch):
    """هادی کریمی is in the tanhoh-custodian set → moein 111003, single line, no settlement split."""
    async def tanhoh_codes(self):
        return {"251004"}  # the stub's «هادی کریمی» code

    monkeypatch.setattr(rahkaran.RahkaranReader, "tanhoh_codes", tanhoh_codes)
    stub = rahkaran_stub
    stub["balances"] = {
        "251004": {"211238": rahkaran.MoeinBalance("211238", Decimal("8000000"), Decimal("3000000"), Decimal("-900000000"))},
    }
    stub["descriptions"] = {"251004": [f"پرداخت به حساب شبا {SHEBA}"]}

    ((root, _), _) = await make_super_admin_and_user(client)
    batch, _preview = await _upload_and_preview(client, root, stub)
    state = await _start_and_wait(client, root, batch["id"], "run")
    assert state["job_state"] == "done"
    detail = (await client.get(f"{PREFIX}/{batch['id']}", headers=root)).json()
    lines = [l for l in detail["lines"] if l["level4_code"] == "251004"]
    assert lines and all(l["moein_code"] == "111003" for l in lines)
    assert all("tanhoh_moein" in l["flags"] for l in lines)
    assert sum(Decimal(l["debit"]) for l in lines) == Decimal("465000000")  # the row amount, conserved


# ------------------------------------------------------------------- project ladder (fuzzy registered → Rahkaran)

async def _project_state(client, root, project: str):
    """Upload a one-row sheet with this project name, run the job, return (detail, project-code map by norm)."""
    data = _build_single_row_sheet(project=project, name="شرکت بیستون راه ماشین")
    created = (await _upload(client, root, data=data, filename="one.xlsx")).json()
    state = await _start_and_wait(client, root, created["id"], "run")
    assert state["job_state"] == "done", state
    detail = (await client.get(f"{PREFIX}/{created['id']}", headers=root)).json()
    mapping = {c["project_name_norm"]: c for c in (await client.get(f"{PREFIX}/settings/project-codes", headers=root)).json()}
    return detail, mapping


@pytest.mark.asyncio
async def test_registered_project_fuzzy_match_is_used_flagged_and_remembered(client, rahkaran_stub):
    """«چنگول» (typo) is fuzzy-matched to the REGISTERED «چنگوله» — no Rahkaran search — flagged, and saved as auto."""
    ((root, _), _) = await make_super_admin_and_user(client)
    detail, mapping = await _project_state(client, root, "چنگول")
    row, line = detail["rows"][0], detail["lines"][0]
    assert line["level5_code"] == "661279" and row["project_code"] == "661279"
    assert "project_fuzzy" in row["flags"] and "project_no_code" not in line["flags"]
    assert mapping["چنگول"]["source"] == "auto" and mapping["چنگول"]["matched_title"] == "چنگوله"
    assert mapping["چنگوله"]["source"] == "seed"


@pytest.mark.asyncio
async def test_ambiguous_project_stays_empty_with_candidates_and_registers_nothing(client, rahkaran_stub, monkeypatch):
    async def centers(self):
        return [
            rahkaran.DlCandidate("661188", "پروژه بارگیری و حمل باطله معدن 3 گل گهر(گهر پروژه‌ای)"),
            rahkaran.DlCandidate("661277", "احداث خیابان اطراف ساختمان سایت گهر پروژه‌ای"),
        ]

    monkeypatch.setattr(rahkaran.RahkaranReader, "project_centers", centers)
    ((root, _), _) = await make_super_admin_and_user(client)
    detail, mapping = await _project_state(client, root, "گهر پروژه‌ای")
    row, line = detail["rows"][0], detail["lines"][0]
    assert line["level5_code"] is None and row["project_code"] is None
    assert {"project_no_code", "project_ambiguous"} <= set(row["flags"]) and "project_ambiguous" in line["flags"]
    assert {c["code"] for c in row["project_candidates"]} == {"661188", "661277"}
    assert "گهر پروژه ای" not in mapping  # nothing guessed, nothing persisted


@pytest.mark.asyncio
@pytest.mark.parametrize("activity_counts,expected", [({"661001": 2301, "661002": 1}, "661001"), ({"661001": 30, "661002": 20}, None)])
async def test_identical_center_titles_resolved_by_recent_activity(client, rahkaran_stub, monkeypatch, activity_counts, expected):
    """Two centers with the SAME title: only a dominant last-12-month voucher volume picks one; otherwise the user decides."""
    async def centers(self):
        return [rahkaran.DlCandidate("661001", "پروژه آزمون"), rahkaran.DlCandidate("661002", "پروژه  آزمون")]

    async def activity(self, contract_codes):
        return activity_counts

    monkeypatch.setattr(rahkaran.RahkaranReader, "project_centers", centers)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_recent_activity", activity)
    ((root, _), _) = await make_super_admin_and_user(client)
    detail, mapping = await _project_state(client, root, "پروژه آزمون")
    row, line = detail["rows"][0], detail["lines"][0]
    assert line["level5_code"] == expected
    if expected:
        assert "project_found" in row["flags"] and mapping["پروژه آزمون"]["code"] == expected
    else:
        assert "project_ambiguous" in row["flags"] and {c["code"] for c in row["project_candidates"]} == {"661001", "661002"}
