"""Shared setup for daily-expenses tests (same approach as daily_payments): the router is force-mounted (the flag is
off by default), the model/STT/Rahkaran are always stubbed — no test reaches the network or SQL Server."""

import json
import uuid
from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.features.daily_expenses import extraction, reader as de_reader
from app.features.daily_payments import rahkaran
from app.main import app

PREFIX = "/api/v1/daily-expenses"


@pytest.fixture(autouse=True)
def _daily_expenses_routes():
    from app.features.daily_expenses.router import router as de_router

    prefix = get_settings().api_prefix
    if not any(getattr(r, "path", "").startswith(f"{prefix}/daily-expenses") for r in app.routes):
        app.include_router(de_router, prefix=prefix)


class ScriptedProvider:
    """Returns whatever JSON the test put in `script['answer']` (a dict, or a raw string for malformed answers)."""

    def __init__(self, script: dict) -> None:
        self.script = script

    async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
        self.script.setdefault("calls", []).append(messages)
        # `queue` = scripted answers for successive calls (extraction first, then the agent's steps); else `answer` every time
        answer = self.script["queue"].pop(0) if self.script.get("queue") else self.script["answer"]
        text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return {"content": text, "tool_calls": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


@pytest.fixture
def llm(monkeypatch):
    script: dict = {"answer": {"invoices": []}}
    monkeypatch.setattr(extraction, "get_expense_llm_provider", lambda: ScriptedProvider(script))
    return script


@pytest.fixture(autouse=True)
def _offline_person_llm(monkeypatch):
    class _Nothing:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            return {"content": "NOTHING", "tool_calls": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _Nothing())


@pytest.fixture(autouse=True)
def _offline_evidence(monkeypatch):
    async def no_evidence(name_raw):
        return []

    async def no_activity(self, *args, **kwargs):
        return {}

    monkeypatch.setattr(rahkaran, "evidence_search", no_evidence)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_recent_activity", no_activity)
    monkeypatch.setattr(rahkaran.RahkaranReader, "project_activity", no_activity)


def make_candidates() -> list[rahkaran.DlCandidate]:
    names = [
        ("204611", "ابوذر عبدی"),
        ("204060", "حامد کریمی - علی شهابی"),
        ("203316", "مسلم نیک روش"),
        ("205517", "رضا صفایی"),
        ("205205", "محمدحسین ضیاءالدینی دشتخاکی - محمدرضا دولت کردستانی"),
        ("204500", "محمدحسین ضیاءالدینی دشتخاکی - رحیم سلطانی"),
        ("204030", "محمد محسن بیگی - صادق دولت کردستانی"),
        ("200201", "صادق دولت کردستانی"),
        ("661279", "چنگوله"),
        ("208100", "نان بربری حسینی"),
        ("204059", "صدیقه نجف آبادی (سبزی خردکنی)"),
        ("251487", "نجف آبادی پور مسعود"),
        ("201824", "سجاد منتظری(عمده فروشی مواد غذایی منتظری)"),
    ]
    return [rahkaran.DlCandidate(code, name) for code, name in names]


@pytest.fixture
def rahkaran_stub(monkeypatch):
    """Per-person Rahkaran facts keyed by dl code; tests mutate the returned dict."""
    store: dict = {"nets": {}, "tanhoh": set(), "last_payable": {}, "history": {}, "recent_projects": {}, "display": {}, "centers": [],
                   "last_voucher_date": None, "vendor_payments": {}}  # vendor_payments: {word in the shop name: [(account, hits)]}

    async def candidates(self):
        return make_candidates()

    async def balances_many(self, dl_codes, target_codes):
        return {
            code: {sl: rahkaran.MoeinBalance(sl, Decimal(0), Decimal(0), Decimal(net)) for sl, net in store["nets"].get(code, {}).items()}
            for code in dl_codes
        }

    async def tanhoh_codes(self):
        return set(store["tanhoh"])

    async def project_centers(self):
        return list(store["centers"])

    async def vendor_payment_evidence(self, tokens):
        return [row for word, rows in store["vendor_payments"].items() if word in tokens for row in rows]

    async def last_voucher_date(self):
        return store["last_voucher_date"]

    async def tanhoh_display_names(self, codes):
        return {c: store["display"][c] for c in codes if c in store["display"]}

    async def person_expense_moeins(self, codes):
        from collections import Counter

        return {c: Counter(store["history"].get(c, {})) for c in codes}

    async def last_payable_codes(self, codes, payable):
        return {c: store["last_payable"].get(c) for c in codes}

    async def recent_projects(self, codes):
        return {c: store["recent_projects"].get(c, []) for c in codes}

    for cls, name, fn in [
        (rahkaran.RahkaranReader, "candidates", candidates),
        (rahkaran.RahkaranReader, "balances_many", balances_many),
        (rahkaran.RahkaranReader, "tanhoh_codes", tanhoh_codes),
        (rahkaran.RahkaranReader, "project_centers", project_centers),
        (de_reader.ExpenseReader, "last_voucher_date", last_voucher_date),
        (de_reader.ExpenseReader, "vendor_payment_evidence", vendor_payment_evidence),
        (de_reader.ExpenseReader, "tanhoh_display_names", tanhoh_display_names),
        (de_reader.ExpenseReader, "person_expense_moeins", person_expense_moeins),
        (de_reader.ExpenseReader, "last_payable_codes", last_payable_codes),
        (de_reader.ExpenseReader, "recent_projects", recent_projects),
    ]:
        monkeypatch.setattr(cls, name, fn)
    return store


async def register(client, email: str):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, uuid.UUID(body["user"]["id"])
