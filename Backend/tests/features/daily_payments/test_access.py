"""Access rules of the daily-payments module: delegation, instant revocation, independence from accounting access."""

import uuid

import pytest

from tests.features.daily_payments.conftest import make_super_admin_and_user


async def _grant(client, headers, user_id, enabled=True):
    return await client.put(
        f"/api/v1/admin/users/{user_id}/daily-payments-access", json={"enabled": enabled}, headers=headers
    )


async def _me(client, headers):
    return (await client.get("/api/v1/auth/me", headers=headers)).json()


@pytest.mark.asyncio
async def test_super_admin_grants_and_revokes_and_me_reflects_it(client):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)

    assert (await _me(client, root))["daily_payments_access"] is True  # super admins always
    assert (await _me(client, plain))["daily_payments_access"] is False

    granted = await _grant(client, root, plain_id)
    assert granted.status_code == 200
    assert granted.json()["daily_payments_access"] is True
    assert granted.json()["daily_payments_access_granted_at"] is not None
    assert (await _me(client, plain))["daily_payments_access"] is True  # immediately, no new token

    assert (await _grant(client, root, plain_id, enabled=False)).status_code == 200
    assert (await _me(client, plain))["daily_payments_access"] is False
    re_granted = await _grant(client, root, plain_id, enabled=True)
    assert re_granted.json()["daily_payments_access"] is True


@pytest.mark.asyncio
async def test_only_super_admin_delegates_and_super_admin_target_is_rejected(client):
    ((root, root_id), (plain, plain_id)) = await make_super_admin_and_user(client)
    registered = await client.post("/api/v1/auth/register", json={"email": "boss-dp@example.com", "password": "supersecret"})
    boss = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    boss_id = uuid.UUID(registered.json()["user"]["id"])
    await client.patch(f"/api/v1/admin/users/{boss_id}/role", json={"role": "admin"}, headers=root)
    await _grant(client, root, boss_id)

    assert (await _grant(client, boss, plain_id)).status_code == 403  # an admin holding access cannot delegate
    assert (await _grant(client, plain, plain_id)).status_code == 403
    assert (await _grant(client, root, root_id, enabled=False)).status_code == 400  # no lock-out
    assert (await _grant(client, root, uuid.uuid4())).status_code == 404
    assert (await _me(client, root))["daily_payments_access"] is True


@pytest.mark.asyncio
async def test_access_is_independent_of_accounting_access(client):
    """Granting (or holding) accounting access must NOT open /daily-payments and vice versa."""
    ((root, _), (plain, plain_id)) = await make_super_admin_and_user(client)

    await client.put(f"/api/v1/admin/users/{plain_id}/accounting-access", json={"enabled": True}, headers=root)
    assert (await _me(client, plain))["accounting_access"] is True
    assert (await _me(client, plain))["daily_payments_access"] is False
    assert (await client.get("/api/v1/daily-payments", headers=plain)).status_code == 403

    await _grant(client, root, plain_id)
    assert (await _me(client, plain))["daily_payments_access"] is True
    assert (await client.get("/api/v1/daily-payments", headers=plain)).status_code == 200

    await _grant(client, root, plain_id, enabled=False)
    assert (await _me(client, plain))["accounting_access"] is True  # untouched by the daily-payments revoke
    assert (await client.get("/api/v1/daily-payments", headers=plain)).status_code == 403
