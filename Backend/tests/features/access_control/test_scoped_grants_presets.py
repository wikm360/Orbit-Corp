"""Resource-scoped read grants (one project / one team, even private ones), presets and bulk assignment."""

import uuid


async def _register(client, email):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _world(client):
    admin, _ = await _register(client, "sg-super@example.com")
    leader, leader_id = await _register(client, "sg-leader@example.com")
    viewer, viewer_id = await _register(client, "sg-viewer@example.com")
    other, other_id = await _register(client, "sg-other@example.com")
    t1 = (await client.post("/api/v1/teams", json={"name": "T1"}, headers=admin)).json()["id"]
    t2 = (await client.post("/api/v1/teams", json={"name": "T2"}, headers=admin)).json()["id"]
    await client.post(f"/api/v1/teams/{t1}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    await client.post(f"/api/v1/teams/{t2}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    p = {}
    for name, team, private in [("a_pub", t1, False), ("a_priv", t1, True), ("b_priv", t2, True)]:
        p[name] = (await client.post(f"/api/v1/teams/{team}/projects", json={"name": name, "is_private": private}, headers=leader)).json()["id"]
    return admin, leader, viewer, viewer_id, other, other_id, t1, t2, p


def _grant(client, admin, user_id, scope_type, scope_id, capability="projects.read"):
    return client.post(f"/api/v1/admin/users/{user_id}/grants", json={"capability": capability, "scope_type": scope_type, "scope_id": scope_id}, headers=admin)


async def _can_read(client, headers, pid):
    return (await client.get(f"/api/v1/projects/{pid}/documents", headers=headers)).status_code == 200


async def test_project_scoped_grant_opens_only_that_project_even_if_private(client):
    admin, _, viewer, viewer_id, _, _, _, _, p = await _world(client)
    assert not await _can_read(client, viewer, p["a_priv"])
    r = await _grant(client, admin, viewer_id, "project", p["a_priv"])
    assert r.status_code == 200 and r.json()[0]["scope_name"] == "a_priv"
    assert await _can_read(client, viewer, p["a_priv"])  # private project, no membership
    assert not await _can_read(client, viewer, p["b_priv"]) and not await _can_read(client, viewer, p["a_pub"])
    # still read-only
    assert (await client.post(f"/api/v1/projects/{p['a_priv']}/folders", json={"name": "x"}, headers=viewer)).status_code == 403
    assert (await client.get(f"/api/v1/projects/{p['a_priv']}/memories", headers=viewer)).status_code == 403
    assert [x["access"] for x in (await client.get("/api/v1/projects/mine", headers=viewer)).json()] == ["read_only"]


async def test_team_scoped_grant_covers_all_of_that_teams_projects_and_revoke_is_immediate(client):
    admin, _, viewer, viewer_id, _, _, t1, _, p = await _world(client)
    grants = (await _grant(client, admin, viewer_id, "team", t1)).json()
    assert await _can_read(client, viewer, p["a_pub"]) and await _can_read(client, viewer, p["a_priv"])
    assert not await _can_read(client, viewer, p["b_priv"])  # other team
    assert (await _grant(client, admin, viewer_id, "team", t1)).json() == grants  # idempotent
    r = await client.delete(f"/api/v1/admin/users/{viewer_id}/grants/{grants[0]['id']}", headers=admin)
    assert r.status_code == 200 and r.json() == []
    assert not await _can_read(client, viewer, p["a_priv"])


async def test_grant_validation_and_permissions(client):
    admin, leader, viewer, viewer_id, _, other_id, t1, _, p = await _world(client)
    assert (await _grant(client, leader, viewer_id, "team", t1)).status_code == 403  # super admin only
    assert (await _grant(client, admin, viewer_id, "team", str(uuid.uuid4()))).status_code == 404
    assert (await _grant(client, admin, viewer_id, "folder", p["a_pub"])).status_code == 400  # scope type not allowed
    assert (await _grant(client, admin, viewer_id, "project", p["a_pub"], capability="accounting")).status_code == 400  # not scoped
    me = (await client.get("/api/v1/auth/me", headers=admin)).json()["id"]
    assert (await _grant(client, admin, me, "team", t1)).status_code == 400  # implied role
    # the plain switch API refuses a scoped capability
    r = await client.put(f"/api/v1/admin/users/{viewer_id}/capabilities/projects.read", json={"enabled": True}, headers=admin)
    assert r.status_code == 400
    assert (await client.get(f"/api/v1/admin/users/{viewer_id}/grants", headers=leader)).status_code == 403  # not even admin
    # another user's grants are not affected by this one
    await _grant(client, admin, viewer_id, "team", t1)
    assert (await client.get(f"/api/v1/admin/users/{other_id}/grants", headers=admin)).json() == []


async def test_presets_crud_apply_add_and_replace(client):
    admin, leader, viewer, viewer_id, other, other_id, _, _, p = await _world(client)
    bad = await client.post("/api/v1/admin/presets", json={"name": "x", "capabilities": ["budget_management"]}, headers=admin)
    assert bad.status_code == 400  # requires accounting in the same preset
    assert (await client.post("/api/v1/admin/presets", json={"name": "x", "capabilities": ["projects.read"]}, headers=admin)).status_code == 400  # scoped
    assert (await client.post("/api/v1/admin/presets", json={"name": "x", "capabilities": ["nope"]}, headers=admin)).status_code == 400
    assert (await client.post("/api/v1/admin/presets", json={"name": "ناظر", "capabilities": ["projects.read_all"]}, headers=leader)).status_code == 403

    watcher = (await client.post("/api/v1/admin/presets", json={"name": "ناظر", "capabilities": ["projects.read_all"]}, headers=admin)).json()
    finance = (await client.post("/api/v1/admin/presets", json={"name": "مالی", "description": "d", "capabilities": ["budget_management", "accounting"]}, headers=admin)).json()
    assert finance["capabilities"] == ["accounting", "budget_management"]  # prerequisite first
    assert (await client.post("/api/v1/admin/presets", json={"name": "ناظر", "capabilities": []}, headers=admin)).status_code == 409
    assert {x["name"] for x in (await client.get("/api/v1/admin/presets", headers=admin)).json()} == {"ناظر", "مالی"}

    r = await client.post(f"/api/v1/admin/presets/{finance['id']}/apply", json={"user_ids": [viewer_id, other_id]}, headers=admin)
    assert r.json() == {"updated": 2, "skipped": []}
    assert set((await client.get("/api/v1/auth/me", headers=viewer)).json()["capabilities"]) == {"accounting", "budget_management"}
    # replace: viewer ends with ONLY the watcher capability; other keeps finance (add mode)
    await client.post(f"/api/v1/admin/presets/{watcher['id']}/apply", json={"user_ids": [viewer_id], "mode": "replace"}, headers=admin)
    assert (await client.get("/api/v1/auth/me", headers=viewer)).json()["capabilities"] == ["projects.read_all"]
    assert "accounting" in (await client.get("/api/v1/auth/me", headers=other)).json()["capabilities"]
    # never touches the caller / super admins
    me = (await client.get("/api/v1/auth/me", headers=admin)).json()["id"]
    assert (await client.post(f"/api/v1/admin/presets/{watcher['id']}/apply", json={"user_ids": [me]}, headers=admin)).json() == {"updated": 0, "skipped": [me]}

    upd = await client.put(f"/api/v1/admin/presets/{watcher['id']}", json={"name": "ناظر ۲", "capabilities": []}, headers=admin)
    assert upd.status_code == 200 and upd.json()["name"] == "ناظر ۲"
    assert (await client.delete(f"/api/v1/admin/presets/{watcher['id']}", headers=admin)).status_code == 204
    assert (await client.delete(f"/api/v1/admin/presets/{watcher['id']}", headers=admin)).status_code == 404


async def test_bulk_capability_reports_per_user_failures(client):
    admin, leader, viewer, viewer_id, _, other_id, _, _, _ = await _world(client)
    leader_id = (await client.get("/api/v1/auth/me", headers=leader)).json()["id"]
    super_id = (await client.get("/api/v1/auth/me", headers=admin)).json()["id"]
    r = await client.post("/api/v1/admin/capabilities/technical_office/bulk", json={"user_ids": [viewer_id, other_id, super_id], "enabled": True}, headers=admin)
    body = r.json()
    assert body["updated"] == 2 and [f["user_id"] for f in body["failed"]] == [super_id]  # super admin always has it
    assert "technical_office" in (await client.get("/api/v1/auth/me", headers=viewer)).json()["capabilities"]
    r = await client.post("/api/v1/admin/capabilities/technical_office/bulk", json={"user_ids": [viewer_id], "enabled": False}, headers=admin)
    assert r.json()["updated"] == 1
    assert "technical_office" not in (await client.get("/api/v1/auth/me", headers=viewer)).json()["capabilities"]
    assert (await client.post("/api/v1/admin/capabilities/technical_office/bulk", json={"user_ids": [viewer_id], "enabled": True}, headers=leader)).status_code == 403
