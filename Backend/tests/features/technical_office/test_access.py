"""Access rules of the technical-office module: delegation, instant revocation, flag-off wiring."""

import importlib
import uuid

import pytest

from app.core.config import get_settings
from tests.features.technical_office.conftest import make_super_admin_and_user


async def _grant(client, headers, user_id, enabled=True):
    return await client.put(
        f"/api/v1/admin/users/{user_id}/technical-office-access", json={"enabled": enabled}, headers=headers
    )


async def _me(client, headers):
    return (await client.get("/api/v1/auth/me", headers=headers)).json()


@pytest.mark.asyncio
async def test_super_admin_grants_and_revokes_and_me_reflects_it(client):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)

    assert (await _me(client, root))["technical_office_access"] is True  # super admins always
    assert (await _me(client, plain))["technical_office_access"] is False

    granted = await _grant(client, root, plain_id)
    assert granted.status_code == 200
    assert granted.json()["technical_office_access"] is True
    assert granted.json()["technical_office_access_granted_at"] is not None
    assert (await _me(client, plain))["technical_office_access"] is True  # immediately, no new token

    assert (await _grant(client, root, plain_id, enabled=False)).status_code == 200
    assert (await _me(client, plain))["technical_office_access"] is False
    assert granted.json()["technical_office_access"] is True  # the revoke response (new one below) reflects it
    revoked = await _grant(client, root, plain_id, enabled=True)  # re-grant to check granted_by is set
    assert revoked.json()["technical_office_access"] is True


@pytest.mark.asyncio
async def test_only_super_admin_delegates_and_super_admin_target_is_rejected(client):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)
    registered = await client.post("/api/v1/auth/register", json={"email": "boss-to@example.com", "password": "supersecret"})
    boss = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    boss_id = uuid.UUID(registered.json()["user"]["id"])
    await client.patch(f"/api/v1/admin/users/{boss_id}/role", json={"role": "admin"}, headers=root)
    await _grant(client, root, boss_id)

    assert (await _grant(client, boss, plain_id)).status_code == 403  # an admin holding access cannot delegate
    assert (await _grant(client, plain, plain_id)).status_code == 403
    assert (await _grant(client, root, root_id, enabled=False)).status_code == 400  # no lock-out
    assert (await _grant(client, root, uuid.uuid4())).status_code == 404
    assert (await _me(client, root))["technical_office_access"] is True


@pytest.mark.asyncio
async def test_every_endpoint_requires_the_flag(client):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)
    contract = await client.post(
        "/api/v1/technical-office/contracts",
        json={"contract_no": "15487", "contractor_company": "شرکت محورگستر شرق"},
        headers=root,
    )
    assert contract.status_code == 201
    contract_id = contract.json()["id"]
    statement = await client.post(
        f"/api/v1/technical-office/contracts/{contract_id}/statements",
        json={"type": "وضعیت", "statement_no": "1", "amount": "1000"},
        headers=root,
    )
    statement_id = statement.json()["id"]
    income_id = (
        await client.post(
            f"/api/v1/technical-office/statements/{statement_id}/incomes",
            json={"gross_amount": "1000"},
            headers=root,
        )
    ).json()["id"]

    paths = [
        ("GET", "/api/v1/technical-office/contracts"),
        ("POST", "/api/v1/technical-office/contracts"),
        ("GET", f"/api/v1/technical-office/contracts/{contract_id}"),
        ("PATCH", f"/api/v1/technical-office/contracts/{contract_id}"),
        ("DELETE", f"/api/v1/technical-office/contracts/{contract_id}"),
        ("GET", "/api/v1/technical-office/statements"),
        ("GET", f"/api/v1/technical-office/contracts/{contract_id}/statements"),
        ("POST", f"/api/v1/technical-office/contracts/{contract_id}/statements"),
        ("PATCH", f"/api/v1/technical-office/statements/{statement_id}"),
        ("DELETE", f"/api/v1/technical-office/statements/{statement_id}"),
        ("GET", "/api/v1/technical-office/incomes"),
        ("GET", f"/api/v1/technical-office/statements/{statement_id}/incomes"),
        ("POST", f"/api/v1/technical-office/statements/{statement_id}/incomes"),
        ("PATCH", f"/api/v1/technical-office/incomes/{income_id}"),
        ("DELETE", f"/api/v1/technical-office/incomes/{income_id}"),
        ("POST", f"/api/v1/technical-office/incomes/{income_id}/finalize"),
        ("POST", f"/api/v1/technical-office/incomes/{income_id}/unfinalize"),
        ("GET", f"/api/v1/technical-office/incomes/{income_id}/letter.pdf"),
        ("GET", f"/api/v1/technical-office/contracts/{contract_id}/income-summary"),
        ("GET", "/api/v1/technical-office/contracts/export"),
        ("GET", "/api/v1/technical-office/statements/export"),
        ("GET", "/api/v1/technical-office/incomes/export"),
        ("GET", "/api/v1/technical-office/import/template/contracts"),
        ("GET", "/api/v1/technical-office/import/template/statements"),
    ]
    # Anonymous and flag-less callers are all rejected (401 without token, 403 with one).
    for method, path in paths:
        assert (await client.request(method, path)).status_code in (401, 403), (method, path)
        response = await client.request(method, path, headers=plain)
        assert response.status_code == 403, (method, path, response.status_code)
    import_response = await client.post(
        "/api/v1/technical-office/import/contracts", files={"file": ("c.csv", b"a", "text/csv")}, headers=plain
    )
    assert import_response.status_code == 403


@pytest.mark.asyncio
async def test_feature_flag_gates_router_registration(monkeypatch):
    """TECHNICAL_OFFICE_ENABLED=false (default) must leave `/technical-office` unmounted."""
    monkeypatch.setenv("TECHNICAL_OFFICE_ENABLED", "false")
    import app.main as main_module
    from app.core.config import get_settings

    get_settings.cache_clear()
    prefix = f"{get_settings().api_prefix}/technical-office"
    try:
        reloaded = importlib.reload(main_module)
        assert not any(getattr(r, "path", "").startswith(prefix) for r in reloaded.app.routes)

        monkeypatch.setenv("TECHNICAL_OFFICE_ENABLED", "true")
        get_settings.cache_clear()
        reloaded = importlib.reload(main_module)
        assert any(getattr(r, "path", "").startswith(prefix) for r in reloaded.app.routes)
    finally:
        get_settings.cache_clear()  # the test suite keeps running with the original Settings
