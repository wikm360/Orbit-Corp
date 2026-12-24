"""Actor x action matrix for project-scoped access: the executable form of the table in .agents/03-access-control.md.
Every outcome below must keep holding whichever handler implements it (see app/core/policy.py)."""

import pytest

ACTIONS = ["read", "write_docs", "memory", "members_view", "members_add", "privacy", "group_chat"]

# actor -> allowed actions on a PUBLIC project of the actor's "home" team T (other_leader leads a different team)
PUBLIC = {
    "outsider":     set(),
    "viewer":       {"read"},                                                  # projects.read_all
    "member":       {"read", "members_view", "group_chat"},
    "doc_member":   {"read", "write_docs", "members_view", "group_chat"},      # + delegated `documents`
    "leader":       set(ACTIONS),
    "other_leader": set(),
    "ws_manager":   {"members_view", "members_add"},                           # delegated workspace management: no content
    "admin":        set(ACTIONS),
    "super":        set(ACTIONS),
}
# On a PRIVATE project only the read_all holder's outcome changes (private hides it from them).
PRIVATE = {**PUBLIC, "viewer": set()}


async def _register(client, email):
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _world(client):
    h, ids = {}, {}
    for name in ["super", "admin", "leader", "member", "doc_member", "outsider", "viewer", "other_leader", "ws_manager"]:
        h[name], ids[name] = await _register(client, f"mx-{name}@example.com")  # first = super admin
    s = h["super"]
    await client.patch(f"/api/v1/admin/users/{ids['admin']}/role", json={"role": "admin"}, headers=s)
    await client.put(f"/api/v1/admin/users/{ids['viewer']}/capabilities/projects.read_all", json={"enabled": True}, headers=s)
    await client.put(f"/api/v1/admin/users/{ids['ws_manager']}/capabilities/workspace", json={"enabled": True}, headers=s)
    t = (await client.post("/api/v1/teams", json={"name": "T"}, headers=s)).json()["id"]
    t2 = (await client.post("/api/v1/teams", json={"name": "T2"}, headers=s)).json()["id"]
    for name, role in [("leader", "leader"), ("member", "member"), ("doc_member", "member")]:
        await client.post(f"/api/v1/teams/{t}/members", json={"user_id": ids[name], "role": role}, headers=s)
    await client.post(f"/api/v1/teams/{t2}/members", json={"user_id": ids["other_leader"], "role": "leader"}, headers=s)
    projects = {}
    for label, private in [("public", False), ("private", True)]:
        pid = (await client.post(f"/api/v1/teams/{t}/projects", json={"name": label, "is_private": private}, headers=h["leader"])).json()["id"]
        for name in ("member", "doc_member"):
            await client.post(f"/api/v1/projects/{pid}/members", json={"user_id": ids[name]}, headers=h["leader"])
        await client.put(f"/api/v1/projects/{pid}/members/{ids['doc_member']}/permissions", json={"permissions": ["documents"]}, headers=h["leader"])
        projects[label] = pid
    return h, ids, projects


async def _do(client, action, pid, actor, ids, private):
    base = f"/api/v1/projects/{pid}"
    if action == "read":
        return await client.get(f"{base}/documents", headers=actor)
    if action == "write_docs":
        return await client.post(f"{base}/folders", json={"name": "x"}, headers=actor)
    if action == "memory":
        return await client.get(f"{base}/memories", headers=actor)
    if action == "members_view":
        return await client.get(f"{base}/members", headers=actor)
    if action == "members_add":
        return await client.post(f"{base}/members", json={"user_id": ids["member"]}, headers=actor)
    if action == "privacy":
        return await client.put(f"{base}/privacy", json={"is_private": private}, headers=actor)
    return await client.post("/api/v1/chat/conversations", json={"type": "project_group", "project_id": pid}, headers=actor)


@pytest.mark.parametrize("label", ["public", "private"])
async def test_project_access_matrix(client, label):
    h, ids, projects = await _world(client)
    expected = PUBLIC if label == "public" else PRIVATE
    mismatches = []
    for actor, allowed in expected.items():
        for action in ACTIONS:
            r = await _do(client, action, projects[label], h[actor], ids, label == "private")
            got = r.status_code != 403
            if got != (action in allowed):
                mismatches.append(f"{label}: {actor} {action}: expected {'allow' if action in allowed else '403'}, got {r.status_code}")
    assert not mismatches, "\n".join(mismatches)
