"""Chat uploads wait in the composer until a message takes them: they are linked to exactly one user message, shown with
it, named to the model in its history, and removable only while unsent. Needs Postgres and Redis."""

import uuid

from sqlalchemy import select

from app.core.dependencies import UserContext
from app.features.agent.engine import AgentEngine, AgentTurnResult
from app.features.auth.models import User
from app.features.chat import service
from app.features.chat.models import Conversation

BASE = "/api/v1/chat"


async def _register(client, email: str) -> dict:
    response = await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _conversation(client, headers) -> str:
    return (await client.post(f"{BASE}/conversations", json={"type": "personal"}, headers=headers)).json()["id"]


async def _upload(client, headers, conversation_id: str, name: str) -> str:
    response = await client.post(
        f"{BASE}/conversations/{conversation_id}/documents",
        files={"file": (name, f"content of {name}".encode(), "text/plain")},
        headers=headers,
    )
    assert response.json()["document"]["message_id"] is None
    return response.json()["document"]["id"]


class _FakeEngine:
    async def run_agent_loop(self, db, conversation, context, callback, reasoning_effort=None):
        return AgentTurnResult(content="ok", citations=[], artifacts=[])


def _fake_engine(monkeypatch):
    monkeypatch.setattr(service._agent_engine, "run_agent_loop", _FakeEngine().run_agent_loop)


async def _messages(client, headers, conversation_id: str) -> list[dict]:
    return (await client.get(f"{BASE}/conversations/{conversation_id}", headers=headers)).json()["messages"]


async def test_each_message_keeps_the_files_sent_with_it(client, monkeypatch):
    _fake_engine(monkeypatch)
    headers = await _register(client, "att-order@example.com")
    conversation_id = await _conversation(client, headers)
    first = await _upload(client, headers, conversation_id, "first.txt")
    await client.post(BASE, json={"conversation_id": conversation_id, "message": "one", "attachment_ids": [first]}, headers=headers)
    second = await _upload(client, headers, conversation_id, "second.txt")
    await client.post(BASE, json={"conversation_id": conversation_id, "attachment_ids": [second]}, headers=headers)

    messages = await _messages(client, headers, conversation_id)
    sent = [(m["content"], [a["filename"] for a in m["attachments"]]) for m in messages if m["sender_type"] == "user"]
    assert sent == [("one", ["first.txt"]), ("", ["second.txt"])]
    listing = (await client.get(f"{BASE}/conversations/{conversation_id}/documents", headers=headers)).json()
    assert all(document["message_id"] for document in listing)


async def test_a_file_only_first_message_names_the_conversation(client, monkeypatch):
    _fake_engine(monkeypatch)
    headers = await _register(client, "att-title@example.com")
    conversation_id = await _conversation(client, headers)
    document = await _upload(client, headers, conversation_id, "contract.txt")
    await client.post(BASE, json={"conversation_id": conversation_id, "attachment_ids": [document]}, headers=headers)
    detail = (await client.get(f"{BASE}/conversations/{conversation_id}", headers=headers)).json()
    assert detail["title"] == "contract.txt"


async def test_only_own_unsent_files_of_the_same_chat_can_be_sent(client, monkeypatch):
    _fake_engine(monkeypatch)
    headers = await _register(client, "att-guard@example.com")
    other = await _register(client, "att-guard-other@example.com")
    mine = await _conversation(client, headers)
    theirs = await _conversation(client, other)
    foreign = await _upload(client, other, theirs, "foreign.txt")
    used = await _upload(client, headers, mine, "used.txt")
    await client.post(BASE, json={"conversation_id": mine, "message": "a", "attachment_ids": [used]}, headers=headers)
    before = len(await _messages(client, headers, mine))

    for bad in (foreign, used, str(uuid.uuid4())):
        response = await client.post(BASE, json={"conversation_id": mine, "message": "x", "attachment_ids": [bad]}, headers=headers)
        assert response.status_code == 400
    assert len(await _messages(client, headers, mine)) == before  # nothing was saved
    assert (await client.post(BASE, json={"conversation_id": mine, "message": "  "}, headers=headers)).status_code == 422


async def test_unsent_file_can_be_removed_but_a_sent_one_cannot(client, monkeypatch):
    _fake_engine(monkeypatch)
    headers = await _register(client, "att-delete@example.com")
    outsider = await _register(client, "att-delete-outsider@example.com")
    conversation_id = await _conversation(client, headers)
    pending = await _upload(client, headers, conversation_id, "pending.txt")
    sent = await _upload(client, headers, conversation_id, "sent.txt")
    await client.post(BASE, json={"conversation_id": conversation_id, "attachment_ids": [sent]}, headers=headers)
    url = f"{BASE}/conversations/{conversation_id}/documents"

    assert (await client.delete(f"{url}/{pending}", headers=outsider)).status_code == 403
    assert (await client.delete(f"{url}/{sent}", headers=headers)).status_code == 409
    assert (await client.delete(f"{url}/{pending}", headers=headers)).status_code == 204
    assert [d["id"] for d in (await client.get(url, headers=headers)).json()] == [sent]


async def test_model_history_names_the_files_of_each_message(client, db_session, monkeypatch):
    _fake_engine(monkeypatch)
    headers = await _register(client, "att-history@example.com")
    conversation_id = await _conversation(client, headers)
    document = await _upload(client, headers, conversation_id, "report.txt")
    await client.post(BASE, json={"conversation_id": conversation_id, "message": "read it", "attachment_ids": [document]}, headers=headers)

    user = await db_session.scalar(select(User).where(User.email == "att-history@example.com"))
    conversation = await db_session.get(Conversation, uuid.UUID(conversation_id))
    built = await AgentEngine()._build_messages(db_session, conversation, UserContext(user=user))
    asked = next(m["content"] for m in built if m["role"] == "user")
    assert asked.startswith("read it\n\n") and f"report.txt (document_id: {document})" in asked
