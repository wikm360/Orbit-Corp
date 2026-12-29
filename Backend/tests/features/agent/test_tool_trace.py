from app.features.agent import engine as engine_module
from app.features.agent.engine import AgentEngine
from app.features.agent.tool_trace import ToolLineFilter, tools_line
from app.features.chat.financial import messages_for_reader
from app.features.chat.models import Message, SenderType
from tests.features.agent.test_engine import _context_for, _ScriptedLLMProvider, _seed_user_and_conversation


def _step(tool, **args):
    return {"id": "0", "status": "searching", "tool": tool, "args": args, "state": "completed", "timestamp": 1}


def test_line_names_data_tools_only_and_bounds_its_length():
    steps = [
        {"id": "0", "status": "generating", "state": "completed"},
        _step("recall_project_insights", query="x"),
        _step("query_spreadsheet", sql='SELECT "a"\nFROM t', document_id="d1"),
        _step("query_spreadsheet", sql='SELECT "a"\nFROM t', document_id="d1"),
    ]
    assert tools_line(steps) == '[ابزارهای این پاسخ: query_spreadsheet(document_id="d1", sql="SELECT \\"a\\" FROM t")]'
    assert tools_line(None) == tools_line([_step("remember_project_insight", text="x")]) == ""

    many = tools_line([_step("search_knowledge_base", query=f"q{i} " + "ب" * 500) for i in range(30)])
    assert len(many) < 2100 and "q29 " in many and "q0 " not in many
    assert "…" in many


def test_an_imitated_line_is_removed_from_the_stream_even_when_split():
    echo = ToolLineFilter()
    pieces = ["جواب [۱]\n[ابزار", "های این پاسخ: query_spreadsheet(sql=\"[a]\")]", "\nادامه ["]
    assert "".join(echo.feed(p) for p in pieces) + echo.finish() == "جواب [۱]\nادامه ["


async def test_history_replays_tools_except_behind_hidden_financial_content(db_session, monkeypatch):
    user, conversation = await _seed_user_and_conversation(db_session)
    for content, tool, financial in (("first", "query_spreadsheet", False), ("secret", "ask_accounting_db", True)):
        db_session.add(
            Message(
                conversation_id=conversation.id,
                sender_type=SenderType.ASSISTANT,
                content=content,
                contains_financial=financial,
                steps=[_step(tool, question="مانده حساب")],
            )
        )
        await db_session.commit()

    provider = _ScriptedLLMProvider([[{"type": "content", "delta": "ok\n[ابزارهای این پاسخ: x()]"}]])
    monkeypatch.setattr(engine_module, "get_llm_provider", lambda: provider)
    events = []

    async def callback(event, data):
        events.append((event, data))

    result = await AgentEngine().run_agent_loop(db_session, conversation, _context_for(user), callback)

    history = [m["content"] for m in provider.calls_messages[0] if m["role"] == "assistant"]
    assert history[0].startswith("first\n\n[ابزارهای این پاسخ: query_spreadsheet(")
    assert "ask_accounting_db" not in history[1] and "مانده" not in history[1]
    assert result.content == "ok"
    assert "ابزارهای" not in "".join(d["content"] for e, d in events if e == "delta")


async def test_steps_are_withheld_with_financial_content(db_session):
    _, conversation = await _seed_user_and_conversation(db_session)
    message = Message(
        conversation_id=conversation.id,
        sender_type=SenderType.ASSISTANT,
        content="x",
        contains_financial=True,
        steps=[_step("ask_accounting_db", question="مانده حساب")],
    )
    db_session.add(message)
    await db_session.commit()
    await db_session.refresh(message, ["id", "created_at", "attachments"])

    assert messages_for_reader([message], can_use_accounting=False)[0].steps is None
    assert messages_for_reader([message], can_use_accounting=True)[0].steps
