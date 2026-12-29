import io
import json

import pytest
from openpyxl import Workbook, load_workbook

from app.features.agent import engine as engine_module
from app.features.agent.engine import AgentEngine
from app.features.agent.tools.excel_tools import CreateExcelFileTool, ReadExcelFileTool
from app.features.chat import generated_files
from app.features.chat.models import GeneratedFile, Message, SenderType
from app.features.documents.models import Document, DocumentStatus
from tests.features.agent.test_engine import _context_for, _ScriptedLLMProvider, _seed_user_and_conversation


@pytest.fixture(autouse=True)
def _own_upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(generated_files.settings, "upload_dir", str(tmp_path))


def _open(file_id: str):
    return load_workbook(io.BytesIO(generated_files.file_path(file_id).read_bytes()))


async def _source(db_session, conversation, tmp_path) -> Document:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "data"
    sheet.append(["name", "amount"])
    for row in (["ali", 15979160], ["sara", 20], ["ali", 40]):
        sheet.append(row)
    path = tmp_path / "source.xlsx"
    workbook.save(path)
    document = Document(
        conversation_id=conversation.id, filename="source.xlsx", content_type="x", file_path=str(path),
        status=DocumentStatus.READY, content_hash="0" * 64,
    )
    db_session.add(document)
    await db_session.commit()
    return document


async def test_sheets_come_from_a_query_or_from_written_rows(db_session, tmp_path):
    user, conversation = await _seed_user_and_conversation(db_session)
    context = _context_for(user)
    source = await _source(db_session, conversation, tmp_path)

    result = await CreateExcelFileTool().execute(
        db=db_session, context=context, conversation=conversation, filename="گزارش/جمع",
        sheets=[
            {"name": "جمع", "document_id": str(source.id), "sql": 'SELECT name, SUM(amount) AS total FROM data GROUP BY name ORDER BY name'},
            {"name": "جمع", "columns": ["کد", "مبلغ", "متن", "حساب"], "rows": [["007", "۱۵٬۹۷۹", "=1+1", "1234567890123456789"]]},
        ],
    )

    [artifact] = result.artifacts
    assert artifact["filename"] == "گزارش جمع.xlsx"
    assert [(s["name"], s["rows"]) for s in artifact["sheets"]] == [("جمع", 2), ("جمع (2)", 1)]
    first, second = _open(artifact["file_id"]).worksheets
    assert [[c.value for c in row] for row in first.iter_rows()] == [["name", "total"], ["ali", 15979200], ["sara", 20]]
    code, amount, formula, account = next(second.iter_rows(min_row=2))
    assert (code.value, amount.value, formula.value, formula.data_type, account.value) == (
        "007", 15979, "=1+1", "s", "1234567890123456789",
    )
    assert second.sheet_view.rightToLeft and not first.sheet_view.rightToLeft

    shown = await ReadExcelFileTool().execute(
        db=db_session, context=context, conversation=conversation, file_id=artifact["file_id"]
    )
    assert json.loads(shown.text.split("\n", 1)[1])["sheets"][0]["sql"].startswith("SELECT name")


async def test_a_bad_request_creates_nothing(db_session):
    user, conversation = await _seed_user_and_conversation(db_session)
    result = await engine_module.build_default_registry().dispatch(
        "create_excel_file", json.dumps({"filename": "x", "sheets": [{"name": "a", "columns": ["a", "b"], "rows": [[1]]}]}),
        db=db_session, context=_context_for(user), conversation=conversation,
    )
    assert "expected 2 values" in result.text and not result.artifacts


async def test_history_names_the_files_an_answer_delivered(db_session, monkeypatch):
    user, conversation = await _seed_user_and_conversation(db_session)
    db_session.add(
        Message(
            conversation_id=conversation.id, sender_type=SenderType.ASSISTANT, content="ساختم",
            artifacts=[{"type": "generated_file", "file_id": "f-1", "filename": "a.xlsx"}],
        )
    )
    await db_session.commit()
    provider = _ScriptedLLMProvider([[{"type": "content", "delta": "ok"}]])
    monkeypatch.setattr(engine_module, "get_llm_provider", lambda: provider)

    async def callback(event, data):
        pass

    await AgentEngine().run_agent_loop(db_session, conversation, _context_for(user), callback)

    [history] = [m["content"] for m in provider.calls_messages[0] if m["role"] == "assistant"]
    assert history == "ساختم\n\n[فایل‌های اکسل این پاسخ: a.xlsx (file_id: f-1)]"


async def test_download_needs_accounting_access_when_the_chat_held_accounting_data(client, db_session):
    # The first account of an installation is the super admin (who always has accounting access): use a later one.
    await client.post("/api/v1/auth/register", json={"email": "gf0@example.com", "password": "supersecret"})
    registered = await client.post("/api/v1/auth/register", json={"email": "gf1@example.com", "password": "supersecret"})
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    second = await client.post("/api/v1/auth/register", json={"email": "gf2@example.com", "password": "supersecret"})
    stranger = {"Authorization": f"Bearer {second.json()['access_token']}"}
    created = await client.post("/api/v1/chat/conversations", json={"type": "personal"}, headers=headers)
    conversation_id = created.json()["id"]

    record = GeneratedFile(conversation_id=conversation_id, filename="گزارش.xlsx", spec={}, size_bytes=4)
    db_session.add(record)
    await db_session.commit()
    path = generated_files.file_path(record.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"data")
    url = f"/api/v1/chat/conversations/{conversation_id}/generated-files/{record.id}"

    ok = await client.get(url, headers=headers)
    assert ok.status_code == 200 and ok.content == b"data"
    assert (await client.get(url, headers=stranger)).status_code == 403

    # The reply that delivered the file turns out to carry accounting data.
    db_session.add(
        Message(
            conversation_id=record.conversation_id, sender_type=SenderType.ASSISTANT, content="x", contains_financial=True,
            artifacts=[{"type": "sql_result"}, {"type": "generated_file", "file_id": str(record.id)}],
        )
    )
    await db_session.commit()
    assert (await client.get(url, headers=headers)).status_code == 403
