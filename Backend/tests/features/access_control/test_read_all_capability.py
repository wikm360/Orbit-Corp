"""`projects.read_all`: org-wide READ-ONLY access to public projects' documents (and as a chat knowledge base),
excluded for private projects, never granting writes, memory or group chat."""

from sqlalchemy import select

from app.core.dependencies import build_user_context
from app.features.agent.scope import resolve_member_scope, resolve_retrieval_scope
from app.features.auth.models import User
from app.features.chat.models import Conversation, ConversationType

CAP = "projects.read_all"


async def _register(client, email: str) -> tuple[dict, str]:
    body = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


async def _world(client):
    admin, _ = await _register(client, "ra-super@example.com")  # first user = super admin
    leader, leader_id = await _register(client, "ra-leader@example.com")
    member, member_id = await _register(client, "ra-member@example.com")
    viewer, viewer_id = await _register(client, "ra-viewer@example.com")  # in no team at all
    team_id = (await client.post("/api/v1/teams", json={"name": "T"}, headers=admin)).json()["id"]
    await client.post(f"/api/v1/teams/{team_id}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    await client.post(f"/api/v1/teams/{team_id}/members", json={"user_id": member_id, "role": "member"}, headers=admin)
    pub = (await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": "Public"}, headers=leader)).json()["id"]
    priv = (await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": "Secret", "is_private": True}, headers=leader)).json()
    assert priv["is_private"] is True
    for pid in (pub, priv["id"]):
        await client.post(f"/api/v1/projects/{pid}/members", json={"user_id": member_id}, headers=leader)
    return admin, leader, member, viewer, viewer_id, pub, priv["id"]


def _grant(client, admin, user_id, enabled=True, key=CAP):
    return client.put(f"/api/v1/admin/users/{user_id}/capabilities/{key}", json={"enabled": enabled}, headers=admin)


async def test_without_the_capability_a_non_member_sees_nothing(client):
    _, _, _, viewer, _, pub, _ = await _world(client)
    assert (await client.get(f"/api/v1/projects/{pub}/documents", headers=viewer)).status_code == 403
    assert (await client.get(f"/api/v1/projects/{pub}", headers=viewer)).status_code == 403
    assert (await client.get("/api/v1/projects/mine", headers=viewer)).json() == []
    r = await client.post("/api/v1/chat/conversations", json={"type": "personal", "linked_project_id": pub}, headers=viewer)
    assert r.status_code == 403


async def test_only_super_admin_grants_and_roles_that_imply_it_are_refused(client):
    admin, leader, _, viewer, viewer_id, _, _ = await _world(client)
    assert (await _grant(client, leader, viewer_id)).status_code == 403
    assert (await _grant(client, viewer, viewer_id)).status_code == 403  # no self-service
    assert (await _grant(client, admin, viewer_id, key="nope")).status_code == 404
    me_admin = (await client.get("/api/v1/auth/me", headers=admin)).json()
    assert (await _grant(client, admin, me_admin["id"])).status_code == 400  # super admin has it implicitly
    assert CAP in me_admin["capabilities"]
    granted = await _grant(client, admin, viewer_id)
    assert granted.status_code == 200 and granted.json()["capabilities"] == [CAP]
    assert (await client.get("/api/v1/auth/me", headers=viewer)).json()["capabilities"] == [CAP]
    registry = (await client.get("/api/v1/admin/capabilities", headers=admin)).json()
    assert CAP in {c["key"] for c in registry} and len(registry) == 10


async def test_holder_reads_public_project_documents_but_cannot_write(client):
    admin, leader, member, viewer, viewer_id, pub, _ = await _world(client)
    await _grant(client, admin, viewer_id)

    assert (await client.get(f"/api/v1/projects/{pub}/documents", headers=viewer)).status_code == 200
    assert (await client.get(f"/api/v1/projects/{pub}/files", headers=viewer)).status_code == 200
    assert (await client.get(f"/api/v1/projects/{pub}/folders", headers=viewer)).status_code == 200
    got = (await client.get(f"/api/v1/projects/{pub}", headers=viewer)).json()
    assert got["access"] == "read_only" and got["my_permissions"] == []

    # Every write / membership-only surface stays closed.
    assert (await client.post(f"/api/v1/projects/{pub}/folders", json={"name": "x"}, headers=viewer)).status_code == 403
    assert (await client.post(f"/api/v1/projects/{pub}/documents", files={"file": ("a.txt", b"hi")}, headers=viewer)).status_code == 403
    assert (await client.get(f"/api/v1/projects/{pub}/memories", headers=viewer)).status_code == 403
    assert (await client.get(f"/api/v1/projects/{pub}/members", headers=viewer)).status_code == 403
    assert (await client.post(f"/api/v1/projects/{pub}/members", json={"user_id": viewer_id}, headers=viewer)).status_code == 403
    assert (await client.put(f"/api/v1/projects/{pub}/privacy", json={"is_private": True}, headers=viewer)).status_code == 403
    r = await client.post("/api/v1/chat/conversations", json={"type": "group", "project_id": pub}, headers=viewer)
    assert r.status_code in (403, 422)

    mine = (await client.get("/api/v1/projects/mine", headers=viewer)).json()
    assert [(p["id"], p["access"]) for p in mine] == [(pub, "read_only")]
    # A real member keeps access="member".
    assert [p["access"] for p in (await client.get("/api/v1/projects/mine", headers=member)).json()] == ["member", "member"]


async def test_holder_can_link_a_public_project_in_a_personal_chat_but_memory_scope_stays_member_only(client, db_session):
    admin, _, _, viewer, viewer_id, pub, _ = await _world(client)
    await _grant(client, admin, viewer_id)
    r = await client.post("/api/v1/chat/conversations", json={"type": "personal", "linked_project_id": pub}, headers=viewer)
    assert r.status_code == 200
    conversation = await db_session.get(Conversation, r.json()["id"])

    user = (await db_session.execute(select(User).where(User.id == viewer_id))).scalar_one()
    context = await build_user_context(db_session, user)
    assert str(resolve_retrieval_scope(context, conversation)) == pub  # documents/files/spreadsheets: readable
    assert resolve_member_scope(context, conversation) is None  # project memory: members only


async def test_revoking_takes_effect_on_the_next_request_and_unlinks_the_scope(client, db_session):
    admin, _, _, viewer, viewer_id, pub, _ = await _world(client)
    await _grant(client, admin, viewer_id)
    conv = (await client.post("/api/v1/chat/conversations", json={"type": "personal", "linked_project_id": pub}, headers=viewer)).json()
    assert (await _grant(client, admin, viewer_id, enabled=False)).json()["capabilities"] == []
    assert (await client.get(f"/api/v1/projects/{pub}/documents", headers=viewer)).status_code == 403

    db_session.expire_all()
    user = (await db_session.execute(select(User).where(User.id == viewer_id))).scalar_one()
    context = await build_user_context(db_session, user)
    assert resolve_retrieval_scope(context, await db_session.get(Conversation, conv["id"])) is None


async def test_private_projects_are_invisible_to_holders_and_the_flag_is_switchable(client):
    admin, leader, member, viewer, viewer_id, pub, priv = await _world(client)
    await _grant(client, admin, viewer_id)
    assert (await client.get(f"/api/v1/projects/{priv}/documents", headers=viewer)).status_code == 403
    assert (await client.get(f"/api/v1/projects/{priv}", headers=viewer)).status_code == 403
    assert (await client.post("/api/v1/chat/conversations", json={"type": "personal", "linked_project_id": priv}, headers=viewer)).status_code == 403
    assert {p["id"] for p in (await client.get("/api/v1/projects/mine", headers=viewer)).json()} == {pub}
    # Members and the leader are unaffected by privacy.
    assert (await client.get(f"/api/v1/projects/{priv}/documents", headers=member)).status_code == 200

    # Only the team's leader / an admin flips it; members cannot.
    assert (await client.put(f"/api/v1/projects/{priv}/privacy", json={"is_private": False}, headers=member)).status_code == 403
    assert (await client.put(f"/api/v1/projects/{priv}/privacy", json={"is_private": False}, headers=leader)).json()["is_private"] is False
    assert (await client.get(f"/api/v1/projects/{priv}/documents", headers=viewer)).status_code == 200
    assert (await client.put(f"/api/v1/projects/{pub}/privacy", json={"is_private": True}, headers=admin)).status_code == 200
    assert (await client.get(f"/api/v1/projects/{pub}/documents", headers=viewer)).status_code == 403


async def test_admin_project_overview_lists_privacy(client):
    admin, _, _, viewer, _, pub, priv = await _world(client)
    rows = {p["id"]: p for p in (await client.get("/api/v1/admin/projects", headers=admin)).json()}
    assert rows[pub]["is_private"] is False and rows[priv]["is_private"] is True and rows[pub]["team_name"] == "T"
    assert (await client.get("/api/v1/admin/projects", headers=viewer)).status_code == 403
