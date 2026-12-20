"""Shared setup for daily-payments tests.

The production app only mounts `/daily-payments` when `DAILY_PAYMENTS_ENABLED=true`
(default false in the test env), so this fixture force-includes the router into the
test app once — the same trick `tests/features/technical_office/conftest.py` uses.
The feature switch itself is proven by `test_api.py::test_router_mounting_switch`,
which imports `app.main` in a subprocess with the flag off/on.

Every test environment stubs the LLM provider factory so a preview with unmatched
rows can never reach the network ( Rahkaran reader methods are stubbed per test).
"""

import uuid

import pytest

from app.core.config import get_settings
from app.main import app


@pytest.fixture(autouse=True)
def _daily_payments_routes():
    from app.features.daily_payments.router import router as daily_payments_router

    prefix = get_settings().api_prefix
    if not any(getattr(r, "path", "").startswith(f"{prefix}/daily-payments") for r in app.routes):
        app.include_router(daily_payments_router, prefix=prefix)


@pytest.fixture(autouse=True)
def _offline_llm(monkeypatch):
    """Default LLM answer is NOTHING (no suggestion, no sheba) — tests script their own provider when needed."""
    from app.features.daily_payments import rahkaran

    class _NothingProvider:
        async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
            return {"content": "NOTHING", "tool_calls": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0}}

    monkeypatch.setattr(rahkaran, "get_match_llm_provider", lambda: _NothingProvider())


@pytest.fixture(autouse=True)
def _offline_evidence(monkeypatch):
    """Voucher-evidence search and project-activity queries hit the real SQL Server — stubbed offline
    (no evidence / no activity) unless a test scripts them."""
    from app.features.daily_payments import rahkaran as dp_rahkaran

    async def no_evidence(name_raw):
        return []

    async def no_activity(self, dl_codes, contract_code):
        return {}

    async def no_recent_activity(self, contract_codes):
        return {}

    monkeypatch.setattr(dp_rahkaran, "evidence_search", no_evidence)
    monkeypatch.setattr(dp_rahkaran.RahkaranReader, "project_recent_activity", no_recent_activity)
    monkeypatch.setattr(dp_rahkaran.RahkaranReader, "project_activity", no_activity)


async def register(client, email: str):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, uuid.UUID(body["user"]["id"])


async def make_super_admin_and_user(client):
    """First registration = super admin (always holds daily-payments access); second = plain user (403)."""
    return await register(client, "root-dp@example.com"), await register(client, "plain-dp@example.com")
