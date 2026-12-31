"""`/auth/me/navigation`: the «کارپوشه» section is only for people who manage a project's memory."""

API = "/api/v1"


async def _register(client, email):
    body = (await client.post(f"{API}/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _manages(client, headers) -> bool:
    response = await client.get(f"{API}/auth/me/navigation", headers=headers)
    assert response.status_code == 200
    return response.json()["manages_projects"]


async def test_manages_projects_follows_leadership_and_memory_permission(client):
    admin, _ = await _register(client, "nav-admin@example.com")
    leader, leader_id = await _register(client, "nav-leader@example.com")
    member, member_id = await _register(client, "nav-member@example.com")
    team_id = (await client.post(f"{API}/teams", json={"name": "nav"}, headers=admin)).json()["id"]
    await client.post(f"{API}/teams/{team_id}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    await client.post(f"{API}/teams/{team_id}/members", json={"user_id": member_id, "role": "member"}, headers=admin)

    assert await _manages(client, admin)
    assert not await _manages(client, leader)  # a team with no project yet: nothing to manage
    project_id = (await client.post(f"{API}/teams/{team_id}/projects", json={"name": "p"}, headers=leader)).json()["id"]
    assert await _manages(client, leader)

    added = await client.post(f"{API}/projects/{project_id}/members", json={"user_id": member_id}, headers=leader)
    assert added.status_code < 300, added.text
    assert not await _manages(client, member)  # plain membership (and `documents`) is not enough
    for permissions, expected in ((["documents"], False), (["memory"], True)):
        updated = await client.put(f"{API}/projects/{project_id}/members/{member_id}/permissions", json={"permissions": permissions}, headers=leader)
        assert updated.status_code == 200, updated.text
        assert await _manages(client, member) is expected
