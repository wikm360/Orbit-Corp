import json
import uuid
import pytest

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.features.agent.engine import AgentEngine
from app.features.agent.tools.accounting_tools import AskAccountingDbTool
from app.features.agent.tools.registry import build_default_registry
from app.features.auth.models import User, UserRole
from app.features.chat.models import Conversation, ConversationType, Message, SenderType


class _ScriptedLLMProvider:
    def __init__(self, steps: list[list[dict]]):
        self._steps = steps
        self.calls: list[list[dict] | None] = []

    def stream_chat(self, messages, tools=None, tool_choice="auto"):
        self.calls.append(tools)
        events = self._steps[len(self.calls) - 1]
        return self._stream(events)

    async def _stream(self, events):
        for event in events:
            yield event


@pytest.mark.asyncio
async def test_ask_accounting_db_tool_in_registry(monkeypatch):
    settings = get_settings()

    # Enabled
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    reg_enabled = build_default_registry()
    tool_names_enabled = [t.name for t in reg_enabled._tools.values()]
    assert "ask_accounting_db" in tool_names_enabled

    # Disabled
    monkeypatch.setattr(settings, "rahkaran_db_enabled", False)
    reg_disabled = build_default_registry()
    tool_names_disabled = [t.name for t in reg_disabled._tools.values()]
    assert "ask_accounting_db" not in tool_names_disabled


@pytest.mark.asyncio
async def test_agent_engine_dispatches_accounting_tool(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)

    # Mock the service entry point used by the tool
    from app.features.db_connector.service import AccountingAnswer

    async def mock_query(db, *, question, user_id, conversation_id, **kwargs):
        return AccountingAnswer(text=f"پاسخ شبیه‌سازی‌شده برای: {question}")

    monkeypatch.setattr("app.features.db_connector.service.run_accounting_query", mock_query)

    user = User(
        id=uuid.uuid4(),
        email="test-agent@example.com",
        hashed_password="pw",
        role=UserRole.ADMIN,
    )
    db_session.add(user)
    await db_session.flush()

    conv = Conversation(
        id=uuid.uuid4(),
        type=ConversationType.PERSONAL,
        created_by=user.id,
        title="تست ابزار حسابداری",
    )
    db_session.add(conv)
    await db_session.flush()

    db_session.add(
        Message(
            conversation_id=conv.id,
            sender_type=SenderType.USER,
            sender_id=user.id,
            content="مانده حساب چقدر است؟",
            sources=[],
        )
    )
    await db_session.commit()

    # Scripted LLM calls:
    # 1. Ask tool
    # 2. Final response
    scripted_steps = [
        [
            {
                "type": "tool_calls",
                "calls": [
                    {
                        "id": "call_1",
                        "name": "ask_accounting_db",
                        "arguments": json.dumps({"question": "مانده حساب چقدر است؟"}),
                    }
                ],
            }
        ],
        [
            {"type": "content", "delta": "بر اساس اطلاعات، مانده حساب مشخص است."},
        ],
    ]
    provider = _ScriptedLLMProvider(scripted_steps)
    monkeypatch.setattr("app.features.agent.engine.get_llm_provider", lambda: provider)

    activities = []

    async def callback(event_type: str, data: dict):
        if event_type == "agent_activity":
            activities.append(data)

    engine = AgentEngine()
    context = UserContext(user=user)
    turn_result = await engine.run_agent_loop(
        db=db_session,
        conversation=conv,
        context=context,
        callback=callback,
    )

    assert "مانده حساب مشخص است" in turn_result.content
    statuses = [a.get("status") for a in activities]
    assert "querying_database" in statuses


@pytest.mark.asyncio
async def test_accounting_tool_follows_the_delegated_permission_not_the_role(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "rahkaran_db_enabled", True)

    def user(role, access=False):
        return User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=role, accounting_access=access)

    personal = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=uuid.uuid4(), title="t")
    group = Conversation(id=uuid.uuid4(), type=ConversationType.PROJECT_GROUP, project_id=uuid.uuid4(), title="g")
    reg = build_default_registry()

    def offered(u, conv):
        return "ask_accounting_db" in [t["function"]["name"] for t in reg.to_openai_tools(UserContext(user=u), conv)]

    assert not offered(user(UserRole.USER), personal)
    assert not offered(user(UserRole.ADMIN), personal)  # an admin without the grant has no access
    assert offered(user(UserRole.USER, access=True), personal)  # a plain user with the grant has
    assert offered(user(UserRole.ADMIN, access=True), personal)
    assert offered(user(UserRole.SUPER_ADMIN), personal)  # super admins always
    assert not offered(user(UserRole.SUPER_ADMIN), group)  # never in a group chat: everybody there would read the reply

    for denied, conv in ((user(UserRole.ADMIN), personal), (user(UserRole.SUPER_ADMIN), group)):
        result = await reg.dispatch(
            "ask_accounting_db",
            json.dumps({"question": "حقوق مدیران چقدر است؟"}),
            db=db_session,
            context=UserContext(user=denied),
            conversation=conv,
        )
        assert "Permission Denied" in result.text


# ---------------- present_accounting_result (phase 2: final/source artifact roles) ----------------


def _artifact_for(question: str) -> dict:
    from app.features.db_connector.artifacts import build_sql_result_artifact

    qid = str(uuid.uuid4())
    artifact = build_sql_result_artifact(
        query_id=qid,
        question=question,
        sql="SELECT 1",
        columns=["name"],
        rows=[["x"]],
        truncated=False,
        duration_ms=1,
        data_as_of={},
        max_rows=100,
    )
    return artifact


@pytest.mark.asyncio
async def test_present_result_tool_registry_and_permissions(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    reg = build_default_registry()
    assert "present_accounting_result" in [t.name for t in reg._tools.values()]

    monkeypatch.setattr(settings, "rahkaran_db_enabled", False)
    assert "present_accounting_result" not in [t.name for t in build_default_registry()._tools.values()]

    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    reg = build_default_registry()
    personal = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=uuid.uuid4(), title="t")
    group = Conversation(id=uuid.uuid4(), type=ConversationType.PROJECT_GROUP, project_id=uuid.uuid4(), title="g")

    def user(access=False):
        return User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.USER, accounting_access=access)

    assert "present_accounting_result" in [t["function"]["name"] for t in reg.to_openai_tools(UserContext(user=user(True)), personal)]
    assert "present_accounting_result" not in [t["function"]["name"] for t in reg.to_openai_tools(UserContext(user=user(False)), personal)]
    denied = await reg.dispatch("present_accounting_result", json.dumps({"result_id": str(uuid.uuid4())}),
                                db=None, context=UserContext(user=user(False)), conversation=personal)
    assert "Permission Denied" in denied.text


@pytest.mark.asyncio
async def test_engine_marks_final_result_via_present_tool(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)

    artifact = _artifact_for("بیمه‌نامه‌های منقضی")
    from app.features.db_connector.service import AccountingAnswer

    async def mock_query(db, *, question, user_id, conversation_id, **kwargs):
        return AccountingAnswer(text=f"result: {question}", artifact=artifact, query_id=artifact["query_id"])

    monkeypatch.setattr("app.features.db_connector.service.run_accounting_query", mock_query)

    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.ADMIN, accounting_access=True)
    db_session.add(user)
    conv = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=user.id, title="t")
    db_session.add(conv)
    db_session.add(Message(conversation_id=conv.id, sender_type=SenderType.USER, sender_id=user.id, content="ق", sources=[]))
    await db_session.commit()

    qid = artifact["query_id"]
    provider = _ScriptedLLMProvider(
        [
            [{"type": "tool_calls", "calls": [{"id": "c1", "name": "ask_accounting_db", "arguments": json.dumps({"question": "ق"})}]}],
            [{"type": "tool_calls", "calls": [{"id": "c2", "name": "present_accounting_result",
                                               "arguments": json.dumps({"result_id": qid, "title": "پاسخ", "note": "ملاک انقضا"})}]}],
            [{"type": "content", "delta": "پاسخ نهایی"}],
        ]
    )
    monkeypatch.setattr("app.features.agent.engine.get_llm_provider", lambda: provider)

    streamed = []

    async def callback(event_type: str, data: dict):
        if event_type == "artifact":
            streamed.append(data["artifact"])

    result = await AgentEngine().run_agent_loop(db=db_session, conversation=conv, context=UserContext(user=user), callback=callback)

    sql_artifacts = [a for a in result.artifacts if a["type"] == "sql_result"]
    assert len(sql_artifacts) == 1
    assert sql_artifacts[0]["role"] == "final"
    assert sql_artifacts[0]["title"] == "پاسخ"
    assert all(a["type"] != "sql_result_role" for a in result.artifacts)  # marker never leaks to the client
    assert any(a["type"] == "sql_result" and a["role"] == "final" for a in streamed)  # updated artifact re-streamed live


@pytest.mark.asyncio
async def test_engine_fallback_marks_last_non_empty_result(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)

    artifacts = [_artifact_for("کاوش اول"), _artifact_for("پاسخ نهایی")]
    from app.features.db_connector.service import AccountingAnswer
    calls = {"n": 0}

    async def mock_query(db, *, question, user_id, conversation_id, **kwargs):
        artifact = artifacts[calls["n"]]
        calls["n"] += 1
        return AccountingAnswer(text="x", artifact=artifact, query_id=artifact["query_id"])

    monkeypatch.setattr("app.features.db_connector.service.run_accounting_query", mock_query)

    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw", role=UserRole.ADMIN, accounting_access=True)
    db_session.add(user)
    conv = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=user.id, title="t")
    db_session.add(conv)
    db_session.add(Message(conversation_id=conv.id, sender_type=SenderType.USER, sender_id=user.id, content="ق", sources=[]))
    await db_session.commit()

    provider = _ScriptedLLMProvider(
        [
            [{"type": "tool_calls", "calls": [{"id": "c1", "name": "ask_accounting_db", "arguments": json.dumps({"question": "کاوش"})}]}],
            [{"type": "tool_calls", "calls": [{"id": "c2", "name": "ask_accounting_db", "arguments": json.dumps({"question": "پاسخ"})}]}],
            [{"type": "content", "delta": "پاسخ نهایی"}],
        ]
    )
    monkeypatch.setattr("app.features.agent.engine.get_llm_provider", lambda: provider)

    async def callback(event_type: str, data: dict):
        pass

    result = await AgentEngine().run_agent_loop(db=db_session, conversation=conv, context=UserContext(user=user), callback=callback)

    roles = {a["query_id"]: a["role"] for a in result.artifacts if a["type"] == "sql_result"}
    assert roles[artifacts[0]["query_id"]] == "source"
    assert roles[artifacts[1]["query_id"]] == "final"
