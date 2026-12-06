"""Shared setup for technical-office tests.

The production app only mounts `/technical-office` when `TECHNICAL_OFFICE_ENABLED=true`
(default false in the test env), so this fixture force-includes the router into the
test app once — the same trick `tests/features/volume_report/test_api.py` uses.
"""

import uuid

import pytest

from app.core.config import get_settings
from app.main import app


@pytest.fixture(autouse=True)
def _technical_office_routes():
    from app.features.technical_office.router import router as technical_office_router

    prefix = get_settings().api_prefix
    if not any(getattr(r, "path", "").startswith(f"{prefix}/technical-office") for r in app.routes):
        app.include_router(technical_office_router, prefix=prefix)


async def register(client, email: str):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, uuid.UUID(body["user"]["id"])


async def make_super_admin_and_user(client):
    """First registration = super admin (always holds technical-office access); second = plain user."""
    return await register(client, "root-to@example.com"), await register(client, "plain-to@example.com")
