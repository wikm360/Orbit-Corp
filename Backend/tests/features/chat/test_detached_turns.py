"""A personal-chat turn is a detached background task: it is saved even if nobody follows it, can be re-attached while
running, stopped, and an orphaned one is failed instead of staying "generating" forever."""

import asyncio
import datetime
import uuid

import pytest
from sqlalchemy import select

from app.core.dependencies import UserContext
from app.core.exceptions import ConflictError
from app.features.agent.engine import AgentTurnResult, _load_history
from app.features.auth.models import User
from app.features.chat import service, turns
from app.features.chat.models import Conversation, Message, MessageStatus, SenderType


async def _register(client, email: str) -> dict:
    response = await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _context(db_session, email: str) -> UserContext:
    user = await db_session.scalar(select(User).where(User.email == email))
    return UserContext(user=user)


class _FakeEngine:
    """Stands in for AgentEngine.run_agent_loop: emits a step and some text, then waits for the test to let it finish."""

    def __init__(self, *, fail: bool = False, hang: bool = False):
        self.release = asyncio.Event()
        self.first_text_sent = asyncio.Event()
        self.fail = fail
        self.hang = hang

    async def run_agent_loop(self, db, conversation, context, callback, reasoning_effort=None):
        await callback("agent_activity", {"status": "searching", "tool": "search_knowledge_base", "args": {"query": "q"}})
        await callback("agent_activity", {"status": "generating"})
        await callback("delta", {"content": "Hel"})
        self.first_text_sent.set()
        if self.hang:
            await asyncio.sleep(3600)
        await self.release.wait()
        if self.fail:
            raise RuntimeError("gateway dropped the stream")
        await callback("delta", {"content": "lo"})
        return AgentTurnResult(content="Hello", citations=[], artifacts=[])


@pytest.fixture
def fast_checkpoints(monkeypatch):
    monkeypatch.setattr(turns, "CHECKPOINT_INTERVAL_SECONDS", 0.05)


def _use(monkeypatch, engine: _FakeEngine) -> _FakeEngine:
    monkeypatch.setattr(service._agent_engine, "run_agent_loop", engine.run_agent_loop)
    return engine


async def _wait_for(predicate, timeout: float = 3.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if await predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not reached in time")


async def _reply(db_session, conversation_id) -> Message:
    db_session.expire_all()
    return await db_session.scalar(
        select(Message).where(Message.conversation_id == conversation_id, Message.sender_type == SenderType.ASSISTANT)
    )


async def test_reply_is_saved_even_if_nobody_follows_the_turn(client, db_session, monkeypatch):
    await _register(client, "detached@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    turn = await service.begin_personal_turn(await _context(db_session, "detached@example.com"), None, "Hi there")
    # The client "left": nobody ever calls turns.follow. The turn still runs to the end and is saved.
    await engine.first_text_sent.wait()
    engine.release.set()
    await turn.task

    reply = await _reply(db_session, turn.conversation_id)
    assert (reply.status, reply.content) == (MessageStatus.COMPLETED.value, "Hello")
    assert [s["status"] for s in reply.steps] == ["searching", "generating"]
    assert all(step["state"] == "completed" for step in reply.steps)
    assert turns.get_active_turn(turn.conversation_id) is None


async def test_partial_reply_is_visible_over_rest_and_can_be_reattached(client, db_session, monkeypatch, fast_checkpoints):
    headers = await _register(client, "reattach@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    turn = await service.begin_personal_turn(await _context(db_session, "reattach@example.com"), None, "Question")
    await engine.first_text_sent.wait()

    # Loading the conversation mid-turn shows the checkpointed partial answer, flagged as generating.
    async def checkpointed():
        detail = (await client.get(f"/api/v1/chat/conversations/{turn.conversation_id}", headers=headers)).json()
        return detail["messages"][-1]["content"] == "Hel"

    await _wait_for(checkpointed)
    detail = (await client.get(f"/api/v1/chat/conversations/{turn.conversation_id}", headers=headers)).json()
    assert [m["sender_type"] for m in detail["messages"]] == ["user", "assistant"]
    assert (detail["messages"][-1]["status"], detail["messages"][-1]["content"]) == ("generating", "Hel")
    listed = (await client.get("/api/v1/chat/conversations", headers=headers)).json()
    assert listed[0]["has_active_turn"] is True

    # Re-attach: snapshot of what exists, then the live tail up to `done`.
    frames: list[str] = []

    async def collect():
        async for frame in service.attach_personal_turn(turn.conversation_id, turn.message_id):
            frames.append(frame)

    collector = asyncio.create_task(collect())
    await _wait_for(lambda: asyncio.sleep(0, result=bool(frames)))
    engine.release.set()
    await asyncio.wait_for(collector, 3)
    body = "".join(frames)
    assert body.startswith("event: snapshot")
    assert '"content": "Hel"' in frames[0]
    assert '"content": "lo"' in body and "event: done" in body and '"status": "completed"' in body

    final = (await client.get(f"/api/v1/chat/conversations/{turn.conversation_id}", headers=headers)).json()
    assert (final["messages"][-1]["status"], final["messages"][-1]["content"]) == ("completed", "Hello")
    assert (await client.get("/api/v1/chat/conversations", headers=headers)).json()[0]["has_active_turn"] is False


async def test_second_question_while_answering_is_rejected(client, db_session, monkeypatch):
    await _register(client, "busy@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    context = await _context(db_session, "busy@example.com")
    turn = await service.begin_personal_turn(context, None, "First")
    with pytest.raises(ConflictError):
        await service.begin_personal_turn(context, turn.conversation_id, "Second")
    engine.release.set()
    await turn.task


async def test_generating_reply_is_never_fed_back_as_history(client, db_session, monkeypatch):
    await _register(client, "history@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    turn = await service.begin_personal_turn(await _context(db_session, "history@example.com"), None, "Question")
    await engine.first_text_sent.wait()
    history = await _load_history(db_session, turn.conversation_id)
    assert [m.sender_type for m in history] == [SenderType.USER]
    engine.release.set()
    await turn.task


async def test_stop_keeps_the_partial_answer(client, db_session, monkeypatch):
    headers = await _register(client, "stopper@example.com")
    engine = _use(monkeypatch, _FakeEngine(hang=True))
    turn = await service.begin_personal_turn(await _context(db_session, "stopper@example.com"), None, "Long question")
    await engine.first_text_sent.wait()
    await _wait_for(lambda: asyncio.sleep(0, result=turn.engine_running))

    stopped = await client.post(f"/api/v1/chat/conversations/{turn.conversation_id}/stop", headers=headers)
    assert stopped.json() == {"stopped": True}
    await asyncio.wait_for(turn.task, 3)

    reply = await _reply(db_session, turn.conversation_id)
    assert reply.status == MessageStatus.STOPPED.value
    assert reply.content.startswith("Hel") and "متوقف شد" in reply.content
    again = await client.post(f"/api/v1/chat/conversations/{turn.conversation_id}/stop", headers=headers)
    assert again.json() == {"stopped": False}


async def test_engine_failure_keeps_partial_text_and_marks_failed(client, db_session, monkeypatch):
    await _register(client, "failing@example.com")
    engine = _use(monkeypatch, _FakeEngine(fail=True))
    turn = await service.begin_personal_turn(await _context(db_session, "failing@example.com"), None, "Question")
    await engine.first_text_sent.wait()
    engine.release.set()
    await turn.task
    reply = await _reply(db_session, turn.conversation_id)
    assert reply.status == MessageStatus.FAILED.value
    assert reply.content.startswith("Hel") and "قطع شد" in reply.content


async def test_orphaned_generating_reply_is_failed_but_fresh_one_is_not(client, db_session):
    await _register(client, "orphan@example.com")
    user = await db_session.scalar(select(User).where(User.email == "orphan@example.com"))
    conversation = Conversation(type="personal", created_by=user.id, title="t")
    db_session.add(conversation)
    await db_session.commit()
    now = datetime.datetime.now(datetime.timezone.utc)
    stale = Message(conversation_id=conversation.id, sender_type=SenderType.ASSISTANT, content="half", status="generating", updated_at=now - datetime.timedelta(minutes=5))
    fresh = Message(conversation_id=conversation.id, sender_type=SenderType.ASSISTANT, content="live", status="generating", updated_at=now)
    db_session.add_all([stale, fresh])
    await db_session.commit()

    assert await turns.fail_stale_turns(db_session) == 1
    await db_session.refresh(stale)
    await db_session.refresh(fresh)
    assert stale.status == MessageStatus.FAILED.value and stale.content.startswith("half") and turns.INTERRUPTED_NOTE in stale.content
    assert fresh.status == MessageStatus.GENERATING.value


async def test_only_the_owner_can_follow_or_stop(client, db_session, monkeypatch):
    owner = await _register(client, "owner@example.com")
    other = await _register(client, "intruder@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    turn = await service.begin_personal_turn(await _context(db_session, "owner@example.com"), None, "Private")
    assert (await client.get(f"/api/v1/chat/conversations/{turn.conversation_id}/stream", headers=other)).status_code == 403
    assert (await client.post(f"/api/v1/chat/conversations/{turn.conversation_id}/stop", headers=other)).status_code == 403
    assert (await client.post(f"/api/v1/chat/conversations/{turn.conversation_id}/stop", headers=owner)).status_code == 200
    engine.release.set()
    await asyncio.wait_for(turn.task, 3)


async def test_attach_without_a_running_turn_reports_the_saved_reply(client, db_session, monkeypatch):
    await _register(client, "late@example.com")
    engine = _use(monkeypatch, _FakeEngine())
    turn = await service.begin_personal_turn(await _context(db_session, "late@example.com"), None, "Question")
    await engine.first_text_sent.wait()
    engine.release.set()
    await turn.task

    body = "".join([frame async for frame in service.attach_personal_turn(turn.conversation_id, turn.message_id)])
    assert "event: snapshot" in body and '"content": "Hello"' in body
    assert "event: done" in body and f'"message_id": "{turn.message_id}"' in body
    assert "".join([f async for f in service.attach_personal_turn(turn.conversation_id, uuid.uuid4())]).startswith("event: idle")
