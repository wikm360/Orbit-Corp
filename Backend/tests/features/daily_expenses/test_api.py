"""End to end: transcript → analyse (scripted model) → review/fix → run → export, with Rahkaran/STT stubbed."""

import asyncio
import io

import openpyxl
import pytest

from app.features.daily_expenses import service
from tests.features.daily_expenses.conftest import PREFIX, register

SPOKEN = (
    "شماره سند هزار و چهارصد و پنج دو صفر چهل و هفت یازده در وجه ابوذر عبدی بابت یک فقره فاکتور مصالح "
    "به مبلغ یک میلیارد و پانصد و سی و چهار میلیون و پانصد هزار ریال مورخ بیست و یک مهرماه هزار و چهارصد و پنج"
)

SINGLE = {
    "doc_number_words": "هزار و چهارصد و پنج دو صفر چهل و هفت یازده",
    "payee": "ابوذر عبدی",
    "project": None,
    "invoices": [{
        "payee": None, "project": None, "category": "مصالح", "expense_code": "111778", "confidence": "high",
        "items": [], "vendor": None, "count": 1, "invoice_number": None,
        "amount_words": "یک میلیارد و پانصد و سی و چهار میلیون و پانصد هزار ریال", "amount_digits": "1534500000",
        "date_words": "بیست و یک مهرماه هزار و چهارصد و پنج", "doc_number_words": None, "source": "بابت یک فقره فاکتور مصالح",
    }],
    "notes": [],
}


def invoice(category, code, amount_words, date_words, **extra):
    base = {"payee": None, "project": None, "category": category, "expense_code": code, "confidence": "high", "items": [],
            "vendor": None, "count": 1, "invoice_number": None, "amount_words": amount_words, "amount_digits": None,
            "date_words": date_words, "doc_number_words": None, "source": ""}
    base.update(extra)
    return base


async def wait_job(client, headers, batch_id, timeout=30.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        state = (await client.get(f"{PREFIX}/{batch_id}/job", headers=headers)).json()
        if state.get("job_state") in ("done", "failed", "cancelled"):
            return state
        await asyncio.sleep(0.15)
    raise TimeoutError("job did not finish")


async def create(client, headers, transcript=SPOKEN, project="چنگوله"):
    response = await client.post(PREFIX, json={"transcript": transcript, "default_project_name": project}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def job(client, headers, batch_id, kind):
    response = await client.post(f"{PREFIX}/{batch_id}/{kind}", headers=headers)
    assert response.status_code == 202, response.text
    return await wait_job(client, headers, batch_id)


async def detail(client, headers, batch_id):
    return (await client.get(f"{PREFIX}/{batch_id}", headers=headers)).json()


@pytest.fixture
async def admin(client):
    return (await register(client, "root-de@example.com"))[0]


async def test_users_example_end_to_end(client, admin, llm, rahkaran_stub):
    llm["answer"] = SINGLE
    batch = await create(client, admin)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"

    d = await detail(client, admin, batch["id"])
    assert d["status"] == "analyzed" and len(d["entries"]) == 1
    e = d["entries"][0]
    assert e["amount"] == "1534500000.00" and e["entry_date"] == "1405/07/21"  # from the words, deterministically
    assert (e["level4_code"], e["match_source"], e["project_code"], e["expense_moein"]) == ("204611", "exact", "661279", "111778")
    assert d["sub_number"] == "1405004711" and d["voucher_date"] == "1405/07/21"
    assert d["header_description"] == "بابت 1 فقره فاکتور مصالح = ابوذر عبدی"
    assert "doc_number_ambiguous" in e["flags"]  # «دو صفر» could also be 2,0 — the reviewer is told

    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    assert d["status"] == "ready" and d["last_run"]["balanced"] is True
    debit, credit = d["lines"]
    assert (debit["side"], debit["moein_code"], debit["level4_code"], debit["level5_code"], debit["debit"]) == (
        "debit", "111778", "661279", "204611", "1534500000.00")
    assert (credit["side"], credit["moein_code"], credit["level4_code"], credit["level5_code"], credit["credit"]) == (
        "credit", "211238", "204611", "661279", "1534500000.00")

    response = await client.get(f"{PREFIX}/{batch['id']}/export", headers=admin)
    assert response.status_code == 200
    assert response.headers["x-balanced"] == "true" and response.headers["x-line-count"] == "2"
    ws = openpyxl.load_workbook(io.BytesIO(response.content)).active
    header = [c.value for c in ws[1]]
    col = {name: i for i, name in enumerate(header)}
    r1, r2 = [[c.value for c in ws[i]] for i in (2, 3)]
    assert (r1[col["ردیف کمکی"]], r1[col["شماره فرعی"]], r1[col["تاریخ"]]) == (1, 1405004711, "1405/07/21")
    assert r1[col["شرح"]] == "بابت 1 فقره فاکتور مصالح = ابوذر عبدی"
    assert (r1[col["ردیف قلم"]], r1[col["کد معین"]], r1[col["بدهکار"]], r1[col["بستانکار"]]) == (1, 111778, 1534500000.0, None)
    assert (r1[col["سطح 4"]], r1[col["سطح 5"]]) == (661279, 204611)
    assert (r2[col["ردیف قلم"]], r2[col["کد معین"]], r2[col["بدهکار"]], r2[col["بستانکار"]]) == (2, 211238, None, 1534500000.0)
    assert (r2[col["سطح 4"]], r2[col["سطح 5"]], r2[col["شماره فرعی"]]) == (204611, 661279, 1405004711)


async def test_multi_invoice_tanhoh_voucher_is_dated_by_the_ledger_and_lines_keep_their_own_dates(client, admin, llm, rahkaran_stub):
    rahkaran_stub["last_voucher_date"] = "1405/09/21"
    rahkaran_stub["tanhoh"] = {"204060"}
    rahkaran_stub["nets"]["204060"] = {"111904": 999, "211238": -999}  # ignored for a tanhoh holder
    llm["answer"] = {"doc_number_words": None, "payee": "کریمی-شهابی", "project": "چنگوله", "notes": [], "invoices": [
        invoice("خوراکی", "111720", "سی و سه میلیون و ششصد هزار", "بیست ام مهر ۱۴۰۵", items=["تخم مرغ", "پنیر"]),
        invoice("مصرفی", "111751", "شانزده میلیون و دویست و پنجاه هزار", "بیست و یکم مهر ۱۴۰۵", items=["سفره"]),
        invoice("حمل", "111756", "سه میلیون و هشتصد هزار", "نوزدهم مهر ۱۴۰۵"),
    ]}
    batch = await create(client, admin, project=None)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    assert [e["amount"] for e in d["entries"]] == ["33600000.00", "16250000.00", "3800000.00"]
    assert {e["level4_code"] for e in d["entries"]} == {"204060"}  # «کریمی-شهابی» ↔ «حامد کریمی - علی شهابی»
    assert d["voucher_date"] == "1405/09/21" and d["rahkaran_last_date"] == "1405/09/21"  # the last سند عطف in Rahkaran, not an invoice date
    assert not any(w["code"].startswith("voucher_date") for w in d["warnings"])
    assert d["header_description"] == "بابت 3 فقره فاکتور خوراکی و مصرفی و حمل = کریمی-شهابی"

    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    sides = [(l["side"], l["moein_code"]) for l in d["lines"]]
    assert sides == [("debit", "111720"), ("debit", "111751"), ("debit", "111756"), ("credit", "111003")]
    assert d["lines"][-1]["credit"] == "53650000.00" and d["lines"][-1]["description"] == d["header_description"]
    assert d["lines"][0]["description"].startswith("بابت 1 فقره فاکتور خوراکی(تخم مرغ،پنیر)")
    assert "به تاریخ 1405/07/20" in d["lines"][0]["description"]  # every line carries ITS invoice's date
    assert "به تاریخ 1405/07/21" in d["lines"][1]["description"] and "به تاریخ 1405/07/19" in d["lines"][2]["description"]
    rahkaran_stub["last_voucher_date"] = "1405/09/25"  # a newer voucher appeared before the run → the run re-reads it
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    assert (await detail(client, admin, batch["id"]))["voucher_date"] == "1405/09/25"


async def test_prepayment_then_last_used_payable_code(client, admin, llm, rahkaran_stub):
    rahkaran_stub["nets"]["204611"] = {"111904": 40_000_000}
    rahkaran_stub["last_payable"]["204611"] = "211001"
    llm["answer"] = {**SINGLE, "invoices": [invoice("مصالح", "111778", "صد میلیون", "بیست و یک مهر هزار و چهارصد و پنج")]}
    batch = await create(client, admin)
    await job(client, admin, batch["id"], "analyze")
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    credits = [(l["moein_code"], l["credit"]) for l in (await detail(client, admin, batch["id"]))["lines"] if l["side"] == "credit"]
    assert credits == [("111904", "40000000.00"), ("211001", "60000000.00")]


async def test_run_is_blocked_until_amount_and_expense_are_fixed_and_edits_invalidate_lines(client, admin, llm, rahkaran_stub):
    llm["answer"] = {**SINGLE, "invoices": [invoice("چیز عجیب", "999999", "", "بیست و یک مهر هزار و چهارصد و پنج")]}
    batch = await create(client, admin)
    await job(client, admin, batch["id"], "analyze")
    entry = (await detail(client, admin, batch["id"]))["entries"][0]
    assert "amount_missing" in entry["flags"] and "expense_unclassified" in entry["flags"]  # model may not invent codes
    assert entry["expense_moein"] is None
    blocked = await client.post(f"{PREFIX}/{batch['id']}/run", headers=admin)
    assert blocked.status_code == 400 and "مبلغ" in blocked.text

    fix = await client.put(f"{PREFIX}/{batch['id']}/entries/{entry['id']}", headers=admin,
                           json={"amount": "2500000", "expense_moein": "111751", "remember_category": True})
    assert fix.status_code == 200, fix.text
    assert fix.json()["expense_source"] == "manual" and "amount_missing" not in fix.json()["flags"]
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    assert (await detail(client, admin, batch["id"]))["status"] == "ready"

    # editing after a run drops the now-stale lines — export needs a fresh run
    await client.put(f"{PREFIX}/{batch['id']}/entries/{entry['id']}", headers=admin, json={"amount": "3000000"})
    d = await detail(client, admin, batch["id"])
    assert d["status"] == "analyzed" and d["lines"] == [] and d["input_total"] == "3000000.00"
    assert (await client.get(f"{PREFIX}/{batch['id']}/export", headers=admin)).status_code == 400

    # the confirmed alias now classifies the same spoken category by itself on the next analysis
    llm["answer"] = {**SINGLE, "invoices": [invoice("چیز عجیب", None, "یک میلیون", "بیست و یک مهر هزار و چهارصد و پنج")]}
    await job(client, admin, batch["id"], "analyze")
    again = (await detail(client, admin, batch["id"]))["entries"][0]
    assert (again["expense_moein"], again["expense_source"]) == ("111751", "alias")


async def test_manual_overrides_of_voucher_fields_survive_edits(client, admin, llm, rahkaran_stub):
    llm["answer"] = SINGLE
    batch = await create(client, admin)
    await job(client, admin, batch["id"], "analyze")
    updated = (await client.put(f"{PREFIX}/{batch['id']}", headers=admin,
                                json={"header_description": "شرح دستی", "voucher_date": "1405/08/01"})).json()
    assert updated["header_description"] == "شرح دستی" and updated["voucher_date"] == "1405/08/01"
    entry = updated["entries"][0]
    await client.put(f"{PREFIX}/{batch['id']}/entries/{entry['id']}", headers=admin, json={"amount": "5000"})
    d = await detail(client, admin, batch["id"])
    assert d["header_description"] == "شرح دستی" and d["voucher_date"] == "1405/08/01" and d["sub_number"] == "1405004711"


async def test_bad_model_answer_fails_the_job_without_losing_the_batch(client, admin, llm, rahkaran_stub):
    llm["answer"] = "متاسفانه نتوانستم"
    batch = await create(client, admin)
    state = await job(client, admin, batch["id"], "analyze")
    assert state["job_state"] == "failed" and "JSON" in state["stage"]
    d = await detail(client, admin, batch["id"])
    assert d["transcript"] == SPOKEN and d["status"] == "failed"


async def test_voice_clip_is_transcribed_and_appended(client, admin, monkeypatch):
    class FakeSTT:
        async def transcribe(self, wav_bytes, filename="voice.wav"):
            return "یک فقره فاکتور مصرفی"

        async def aclose(self):
            pass

    monkeypatch.setattr(service, "get_stt_provider", lambda: FakeSTT())
    batch = await create(client, admin, transcript="متن اول")
    response = await client.post(f"{PREFIX}/{batch['id']}/voice", headers=admin,
                                files={"file": ("a.wav", b"RIFFxxxx", "audio/wav")}, data={"duration_seconds": "12.5"})
    assert response.status_code == 200, response.text
    assert response.json()["added_text"] == "یک فقره فاکتور مصرفی"
    d = await detail(client, admin, batch["id"])
    assert d["transcript"] == "متن اول\nیک فقره فاکتور مصرفی" and [c["kind"] for c in d["clips"]] == ["text", "voice"]
    too_long = await client.post(f"{PREFIX}/{batch['id']}/voice", headers=admin,
                                 files={"file": ("a.wav", b"RIFF", "audio/wav")}, data={"duration_seconds": "99999"})
    assert too_long.status_code == 400


async def test_access_rules(client, admin, llm, rahkaran_stub):
    plain, _ = await register(client, "plain-de@example.com")
    assert (await client.get(PREFIX, headers=plain)).status_code == 403  # no daily-payments permission
    batch = await create(client, admin)
    assert (await client.get(f"{PREFIX}/{batch['id']}", headers=plain)).status_code == 403
    assert (await client.post(PREFIX, json={"transcript": "x"}, headers=plain)).status_code == 403
    assert (await client.get(PREFIX)).status_code in (401, 403)
    listing = (await client.get(PREFIX, headers=admin)).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == batch["id"]
    moeins = (await client.get(f"{PREFIX}/settings/moeins", headers=admin)).json()
    assert any(m["sl_code"] == "111778" and m["l5_kind"] == "person" for m in moeins)
    assert any(m["sl_code"] == "111780" and m["l5_kind"] == "equipment" for m in moeins)


async def test_equipment_moein_leaves_level5_empty(client, admin, llm, rahkaran_stub):
    llm["answer"] = {**SINGLE, "invoices": [invoice("قطعات ماشین", "111780", "ده میلیون", "بیست و یک مهر هزار و چهارصد و پنج")]}
    batch = await create(client, admin)
    await job(client, admin, batch["id"], "analyze")
    await job(client, admin, batch["id"], "run")
    debit = (await detail(client, admin, batch["id"]))["lines"][0]
    assert debit["level4_code"] == "661279" and debit["level5_code"] is None and "equipment_unresolved" in debit["flags"]


async def test_ignored_background_speech_is_reported_and_survives_edits(client, admin, llm, rahkaran_stub):
    llm["answer"] = {**SINGLE, "ignored_fragments": ["صد و پنج"]}
    batch = await create(client, admin)
    await job(client, admin, batch["id"], "analyze")
    d = await detail(client, admin, batch["id"])
    assert {"code": "ignored_fragments", "fragments": ["صد و پنج"]} in d["warnings"]
    state = (await client.get(f"{PREFIX}/{batch['id']}/job", headers=admin)).json()
    assert any("صد و پنج" in e["message"] and e["level"] == "warn" for e in state["events"])
    await client.put(f"{PREFIX}/{batch['id']}/entries/{d['entries'][0]['id']}", headers=admin, json={"amount": "5000"})
    assert {"code": "ignored_fragments", "fragments": ["صد و پنج"]} in (await detail(client, admin, batch["id"]))["warnings"]


# ----------------------------------------------------------------------------- layers 1 & 2 on the real garbled sample

STT_REAL = (
    "کی می سند به شمار فرعی هزار و چهارصد و پنج دو صفر چهل و سه صفر سه پروژه زرنسیریز در وجه ضء د نی کردستانی "
    "یک فق فاکتور خوراکی به مبلغ هفتصد و هفتاد هزار ریال به تاریخ سه هفت و چهارصد و پنج یک فره فاکتورصد و پنج کمک های اولیه و بهداشت "
    "به مبلغ بیست میلیون و پانصد هزار ریال تجهیزات پزشکی فراتترب یک فقره صورتحساب اجاره تجهیزات به مبلغ هفت میلیون ریال "
    "اجاره ماشین آلات ساختمانی رحمانی"
)


def real_answer(payee, payee_title=None, doc_words="هزار و چهارصد و پنج دو صفر چهل و سه صفر سه"):
    """What the real model returned for the sample (see the live run), with a configurable payee."""
    return {
        "doc_number_words": doc_words, "payee": payee, "payee_title": payee_title, "project": "زرنسیریز",
        "ignored_fragments": ["یک فره فاکتورصد و پنج"], "notes": [],
        "invoices": [
            invoice("خوراکی", "111720", "هفتصد و هفتاد هزار ریال", "سه هفت و چهارصد و پنج"),
            invoice("درمان", "111723", "بیست میلیون و پانصد هزار ریال", None, confidence="medium", items=["کمک های اولیه", "تجهیزات پزشکی"]),
            invoice("اجاره ماشین آلات", "111752", "هفت میلیون ریال", None, vendor="رحمانی"),
        ],
    }


def holders(rahkaran_stub):
    rahkaran_stub["tanhoh"] = {"205205", "204030"}
    rahkaran_stub["display"] = {"205205": "ضیاالدینی-کردستانی"}


async def test_real_sample_garbled_payee_is_resolved_by_the_agent_and_written_in_house_style(client, admin, llm, rahkaran_stub):
    holders(rahkaran_stub)
    llm["queue"] = [
        real_answer("ضء د نی کردستانی"),  # extraction: the name is still garbled
        {"action": "search_people", "query": "ضء د نی کردستانی"},
        {"action": "final", "code": "205205", "confidence": "high", "reason": "«ضء د نی» ≈ «ضیاءالدینی»"},
    ]
    batch = await create(client, admin, transcript=STT_REAL, project=None)
    state = await job(client, admin, batch["id"], "analyze")
    assert state["job_state"] == "done", state
    d = await detail(client, admin, batch["id"])
    first = d["entries"][0]
    assert (first["level4_code"], first["match_source"], first["confirmed"]) == ("205205", "agent", False)
    assert "agent_match" in first["flags"]
    assert {e["level4_code"] for e in d["entries"]} == {"205205"}  # all three invoices share the one payee
    assert d["sub_number"] == "1405004303" and first["project_code"] == "661285"
    assert d["voucher_date"] == "1405/07/03"  # invoices 2–3 inherit the only spoken date
    assert d["header_description"] == "بابت 3 فقره فاکتور خوراکی و درمان و اجاره ماشین آلات = ضیاالدینی-کردستانی"  # accountants' own style
    assert {"code": "ignored_fragments", "fragments": ["یک فره فاکتورصد و پنج"]} in d["warnings"]
    messages = [e["message"] for e in (await client.get(f"{PREFIX}/{batch['id']}/job", headers=admin)).json()["events"]]
    assert any("agent" in m and "search_people" in m for m in messages)  # the audit trail shows what the agent looked up
    # the extraction prompt carried the known-holders list (layer 1)
    assert "ضیاالدینی-کردستانی" in llm["calls"][0][0]["content"] and "205205" not in llm["calls"][0][0]["content"]
    # and the whole voucher is buildable: tanhoh credit on 111003
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    lines = (await detail(client, admin, batch["id"]))["lines"]
    assert [(l["side"], l["moein_code"]) for l in lines] == [("debit", "111720"), ("debit", "111723"), ("debit", "111752"), ("credit", "111003")]
    assert lines[-1]["credit"] == "28270000.00" and (lines[-1]["level4_code"], lines[-1]["level5_code"]) == ("205205", "661285")


async def test_model_pick_from_the_holders_list_is_validated_and_flagged(client, admin, llm, rahkaran_stub):
    holders(rahkaran_stub)
    llm["answer"] = real_answer("ضء د نی کردستانی", payee_title="محمدحسین ضیاءالدینی دشتخاکی - محمدرضا دولت کردستانی")
    batch = await create(client, admin, transcript=STT_REAL, project=None)
    await job(client, admin, batch["id"], "analyze")
    e = (await detail(client, admin, batch["id"]))["entries"][0]
    assert (e["level4_code"], e["match_source"], e["confirmed"]) == ("205205", "list", False) and "list_match" in e["flags"]
    assert len(llm["calls"]) == 1  # no agent round needed
    # an invented title is simply ignored — it never becomes a code
    llm["answer"] = real_answer("ضء د نی", payee_title="شخص ساختگی که وجود ندارد")
    llm["calls"].clear()
    await job(client, admin, batch["id"], "analyze")
    e = (await detail(client, admin, batch["id"]))["entries"][0]
    assert e["level4_code"] is None


async def test_skeleton_rung_resolves_spacing_variants_without_any_model_call(client, admin, llm, rahkaran_stub):
    holders(rahkaran_stub)
    llm["answer"] = real_answer("ضیا الدینی کردستانی")
    batch = await create(client, admin, transcript=STT_REAL, project=None)
    await job(client, admin, batch["id"], "analyze")
    e = (await detail(client, admin, batch["id"]))["entries"][0]
    assert (e["level4_code"], e["match_source"]) == ("205205", "skeleton") and "skeleton_match" in e["flags"]
    assert len(llm["calls"]) == 1  # only the extraction call — the agent was never needed


async def test_unresolvable_name_without_the_agent_stays_unmatched_and_blocks_nothing(client, admin, llm, rahkaran_stub, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "de_agent_enabled", False)
    llm["answer"] = real_answer("ضء د نی")
    batch = await create(client, admin, transcript=STT_REAL, project=None)
    await job(client, admin, batch["id"], "analyze")
    e = (await detail(client, admin, batch["id"]))["entries"][0]
    assert e["level4_code"] is None and "person_unmatched" in e["flags"] and len(llm["calls"]) == 1
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"  # unmatched is flagged, not blocking


async def test_agent_suggestion_is_accepted_with_one_click(client, admin, llm, rahkaran_stub):
    holders(rahkaran_stub)
    llm["queue"] = [
        real_answer("ض ء د ن ی"),
        {"action": "search_people", "query": "دولت کردستانی"},
        {"action": "final", "code": "205205", "confidence": "high", "reason": "؟"},  # no intact spoken word → only a suggestion
    ]
    batch = await create(client, admin, transcript=STT_REAL, project=None)
    await job(client, admin, batch["id"], "analyze")
    e = (await detail(client, admin, batch["id"]))["entries"][0]
    assert e["level4_code"] is None and e["suggested_level4_code"] == "205205" and "agent_suggestion" in e["flags"]
    accepted = (await client.put(f"{PREFIX}/{batch['id']}/entries/{e['id']}", headers=admin, json={"accept_suggestion": True})).json()
    assert accepted["level4_code"] == "205205" and accepted["confirmed"] is True
    assert "agent_suggestion" not in accepted["flags"] and "person_unmatched" not in accepted["flags"]


async def test_users_example_voucher_dated_by_ledger_and_invoice_date_in_line_description(client, admin, llm, rahkaran_stub):
    rahkaran_stub["last_voucher_date"] = "1405/09/21"
    llm["answer"] = {"doc_number_words": "هزار و چهارصد و پنج دو صفر پنجاه و پنجاه و دو", "payee": "ضیاءدینی سلطانی", "project": "چنگوله",
                     "notes": [], "invoices": [invoice("خوراکی", "111720", "سی و هفت میلیون پانصد هزار ریال", "شانزده هفت چهارصد و پنج", items=["نان"])]}
    batch = await create(client, admin)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    assert d["entries"][0]["entry_date"] == "1405/07/16" and d["voucher_date"] == "1405/09/21"
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    assert d["lines"][0]["description"].startswith("بابت 1 فقره فاکتور خوراکی(نان)") and "به تاریخ 1405/07/16" in d["lines"][0]["description"]
    ws = openpyxl.load_workbook(io.BytesIO((await client.get(f"{PREFIX}/{batch['id']}/export", headers=admin)).content)).active
    col = {c.value: i for i, c in enumerate(ws[1])}
    assert {ws.cell(row=r, column=col["تاریخ"] + 1).value for r in (2, 3)} == {"1405/09/21"}


async def test_without_ledger_date_the_last_invoice_date_is_a_flagged_stopgap(client, admin, llm, rahkaran_stub):
    llm["answer"] = SINGLE
    batch = await create(client, admin)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    assert d["voucher_date"] == "1405/07/21" and any(w["code"] == "voucher_date_from_invoice" for w in d["warnings"])


async def test_spoken_vendor_account_becomes_level5_of_the_debit_and_falls_back_to_the_payee(client, admin, llm, rahkaran_stub):
    llm["answer"] = {"doc_number_words": None, "payee": "ابوذر عبدی", "project": "چنگوله", "notes": [], "invoices": [
        invoice("خوراکی", "111720", "ده میلیون ریال", "شانزده هفت چهارصد و پنج", vendor="فروشگاه نان بربری حسینی"),
        invoice("خوراکی", "111720", "پنج میلیون ریال", "شانزده هفت چهارصد و پنج", vendor="فروشگاه ناشناس"),
        invoice("خوراکی", "111720", "یک میلیون ریال", "شانزده هفت چهارصد و پنج"),
    ]}
    batch = await create(client, admin)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    first, second, third = d["entries"]
    assert (first["vendor_code"], first["vendor_matched_name"]) == ("208100", "نان بربری حسینی")  # «فروشگاه» stripped for the search
    assert second["vendor_code"] is None and "vendor_unmatched" in second["flags"]
    assert third["vendor_code"] is None and "vendor_unmatched" not in third["flags"]
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    debits = [l for l in (await detail(client, admin, batch["id"]))["lines"] if l["side"] == "debit"]
    assert [l["level5_code"] for l in debits] == ["208100", "204611", "204611"]  # vendor first, else the payee
    assert " - نان بربری حسینی " in debits[0]["description"]  # the title found in Rahkaran, not the spoken «فروشگاه …»
    # fixing the shop by hand sets the account and the edit makes the stored lines stale
    fixed = await client.put(f"{PREFIX}/{batch['id']}/entries/{second['id']}", json={"vendor_code": "208100", "vendor_matched_name": "نان بربری حسینی"}, headers=admin)
    assert fixed.json()["vendor_code"] == "208100" and "vendor_unmatched" not in fixed.json()["flags"]
    changed = await client.put(f"{PREFIX}/{batch['id']}/entries/{first['id']}", json={"vendor": "جای دیگر"}, headers=admin)
    assert changed.json()["vendor_code"] is None  # another shop was typed → the old account is dropped
    assert (await detail(client, admin, batch["id"]))["status"] == "analyzed"


async def test_real_sample_vendors_shop_descriptor_payment_evidence_and_unknown_shops(client, admin, llm, rahkaran_stub):
    """The user's real voice sample: «خانم نجف آبادی» is a seller (not the payee), whose account carries the shop in
    parentheses; «زمزم و بهنوش» has no title match but was paid before; the two others have no account at all."""
    rahkaran_stub["vendor_payments"] = {"زمزم": [("201824", 14), ("251487", 1)]}
    llm["answer"] = {"doc_number_words": None, "payee": "ابوذر عبدی", "project": "چنگوله", "notes": [], "invoices": [
        invoice("خوراکی", "111720", "شانزده میلیون ریال", "چهارده هفت و چهارصد و پنج", vendor="نمایندگی زمزم و بهنوش"),
        invoice("خوراکی", "111720", "بیست و پنج میلیون ریال", "چهارده هفت چهارصد و پنج", vendor="مجموعه عطار جل"),
        invoice("خوراکی", "111720", "بیست و چهار میلیون", None, vendor="سبزی خرد کنی، خانم نجف آبادی", items=["سبزی"]),
        invoice("خوراکی", "111720", "بیست و چهار میلیون", None, vendor="سبزی خرد کنی، خانم نجف آبادی", items=["سبزی"]),
        invoice("خوراکی", "111720", "بیست و شش میلیون ریال", None, vendor="شرکت بهنوش ایران"),
    ]}
    batch = await create(client, admin)
    assert (await job(client, admin, batch["id"], "analyze"))["job_state"] == "done"
    d = await detail(client, admin, batch["id"])
    zamzam, attar, sabzi1, sabzi2, behnoush = d["entries"]
    assert zamzam["vendor_code"] == "201824" and "vendor_evidence_match" in zamzam["flags"]
    assert attar["vendor_code"] is None and "vendor_unmatched" in attar["flags"]
    assert sabzi1["vendor_code"] == sabzi2["vendor_code"] == "204059"  # shop descriptor + owner → one account, not the 6 «نجف آبادی»s
    assert behnoush["vendor_code"] is None and "vendor_unmatched" in behnoush["flags"]
    assert (await job(client, admin, batch["id"], "run"))["job_state"] == "done"
    debits = [l for l in (await detail(client, admin, batch["id"]))["lines"] if l["side"] == "debit"]
    assert [l["level5_code"] for l in debits] == ["201824", "204611", "204059", "204059", "204611"]
    assert "صدیقه نجف آبادی (سبزی خردکنی)" in debits[2]["description"]  # the account's own title is written
    # the accountant confirms the evidence match once and wants it remembered for the next voucher
    saved = await client.put(f"{PREFIX}/{batch['id']}/entries/{zamzam['id']}", json={"vendor_code": "201824", "vendor_matched_name": "سجاد منتظری", "remember_vendor": True}, headers=admin)
    assert saved.status_code == 200 and "vendor_evidence_match" not in saved.json()["flags"]
    rahkaran_stub["vendor_payments"] = {}
    second = await create(client, admin)
    llm["answer"] = {"doc_number_words": None, "payee": "ابوذر عبدی", "project": "چنگوله", "notes": [], "invoices": [
        invoice("خوراکی", "111720", "یک میلیون ریال", None, vendor="نمایندگی زمزم و بهنوش")]}
    assert (await job(client, admin, second["id"], "analyze"))["job_state"] == "done"
    again = (await detail(client, admin, second["id"]))["entries"][0]
    assert again["vendor_code"] == "201824" and not any(f.startswith("vendor_") for f in again["flags"])  # alias = automatic
