"""Building a downloadable Excel file in a chat.

Each sheet is either a query over a spreadsheet the chat can already read (the server copies the data itself, so no
figure passes through the model) or rows the model writes out (from the conversation, a PDF, an image)."""

import asyncio
import json
import uuid
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.features.agent.schemas import SourceCitation, ToolExecutionResult
from app.features.agent.tools.base import BaseTool
from app.features.agent.tools.spreadsheet_tools import _load_spreadsheet
from app.features.chat import generated_files
from app.features.chat.models import GeneratedFile
from app.features.documents import spreadsheet

settings = get_settings()

_MAX_SHEETS = 10
_MAX_COLUMNS = 100
_MAX_QUERY_ROWS = 20000
_MAX_WRITTEN_ROWS = 5000
_MAX_TOTAL_ROWS = 50000
_PREVIEW_ROWS = 3
_MAX_SPEC_CHARS = 60000


class CreateExcelFileTool(BaseTool):
    name = "create_excel_file"
    description = (
        "Create an .xlsx file the user can download. Use it when the user asks for an Excel file / spreadsheet output "
        "(«اکسل بده», «خروجی اکسل»). Each sheet has ONE source: (a) `document_id` + `sql` — a SELECT over an uploaded or "
        "project Excel/CSV file (same SQL as query_spreadsheet; call describe_spreadsheet first). The server copies the "
        "result itself: ALWAYS use this for data that is in a spreadsheet, never retype it; name the output columns with AS. "
        "(b) `columns` + `rows` — data you write yourself, for things said in this chat or read from a PDF / Word / image. "
        "Copy every row completely and exactly; never invent, shorten or leave a '...' row. Numbers go in as numbers. "
        "To change a file made earlier, call read_excel_file with its file_id and then create the new version here."
    )
    parameters = {
        "type": "object",
        "properties": {
            "filename": {"type": "string", "description": "Short descriptive name, in the user's language"},
            "sheets": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "document_id": {"type": "string", "description": "Spreadsheet document UUID or filename"},
                        "sql": {"type": "string", "description": "A single SELECT statement"},
                        "columns": {"type": "array", "items": {"type": "string"}},
                        "rows": {"type": "array", "items": {"type": "array", "items": {}}},
                    },
                    "required": ["name"],
                },
            },
        },
        "required": ["filename", "sheets"],
    }

    async def execute(self, *, db, context, conversation, filename: str, sheets: list, **_: Any) -> ToolExecutionResult:
        if not isinstance(sheets, list) or not sheets:
            raise BadRequestError("'sheets' must be a non-empty list")
        if len(sheets) > _MAX_SHEETS:
            raise BadRequestError(f"At most {_MAX_SHEETS} sheets per file")

        built: list[tuple[str, list[str], list[list]]] = []
        spec: list[dict] = []
        citations: list[SourceCitation] = []
        notes: list[str] = []
        taken: set[str] = set()
        total = 0
        for number, sheet in enumerate(sheets, start=1):
            if not isinstance(sheet, dict):
                raise BadRequestError(f"Sheet {number} must be an object")
            name = generated_files.safe_sheet_name(sheet.get("name") or f"Sheet{number}", taken)
            if sheet.get("sql"):
                document, tables = await _load_spreadsheet(db, context, conversation, str(sheet.get("document_id") or ""))
                result = await asyncio.to_thread(
                    spreadsheet.run_query,
                    tables,
                    str(sheet["sql"]),
                    max_rows=_MAX_QUERY_ROWS,
                    timeout_seconds=settings.spreadsheet_query_timeout_seconds,
                )
                if not result.rows:
                    raise BadRequestError(f"Sheet '{name}': the query returned no rows, so no file was made. Fix the query.")
                columns, rows = result.columns, result.rows
                if result.truncated:
                    notes.append(f"Sheet '{name}' was cut at {_MAX_QUERY_ROWS} rows - tell the user.")
                spec.append({"name": name, "document_id": str(document.id), "sql": str(sheet["sql"])})
                citations.append(
                    SourceCitation(
                        document_id=str(document.id), document_filename=document.filename,
                        chunk_index=-1, snippet=name, score=1.0,
                    )
                )
            else:
                columns, rows = _written_rows(name, sheet)
                spec.append({"name": name, "columns": columns, "rows": rows})
                rows = [[_typed(v) for v in row] for row in rows]
            if not 0 < len(columns) <= _MAX_COLUMNS:
                raise BadRequestError(f"Sheet '{name}' needs between 1 and {_MAX_COLUMNS} columns")
            total += len(rows)
            if total > _MAX_TOTAL_ROWS:
                raise BadRequestError(f"Too many rows (limit {_MAX_TOTAL_ROWS}); aggregate or filter the data")
            built.append((name, columns, rows))

        data = await asyncio.to_thread(generated_files.build_workbook, built)
        record = GeneratedFile(
            id=uuid.uuid4(),
            conversation_id=conversation.id,
            created_by=context.id,
            filename=generated_files.safe_filename(filename),
            spec={"sheets": spec},
            requires_accounting=await generated_files.chat_has_financial_messages(db, conversation.id),
            size_bytes=len(data),
        )
        path = generated_files.file_path(record.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        db.add(record)
        await db.commit()

        lines = [
            f"File created: {record.filename} (file_id: {record.id}). A download card is shown under your answer: "
            "say briefly what is in the file; do NOT write a link or repeat the table.",
            *notes,
        ]
        for name, columns, rows in built:
            lines.append(f"Sheet '{name}': {len(rows)} data rows. First rows:")
            lines.append(spreadsheet.markdown_table(columns, rows[:_PREVIEW_ROWS]))
        artifact = {
            "type": "generated_file",
            "version": 1,
            "file_id": str(record.id),
            "filename": record.filename,
            "size_bytes": record.size_bytes,
            "sheets": [{"name": name, "rows": len(rows), "columns": len(columns)} for name, columns, rows in built],
        }
        return ToolExecutionResult(text="\n".join(lines), citations=citations, artifacts=[artifact])


def _written_rows(name: str, sheet: dict) -> tuple[list[str], list[list]]:
    columns, rows = sheet.get("columns"), sheet.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list) or not rows:
        raise BadRequestError(f"Sheet '{name}' needs either document_id + sql, or columns + rows")
    if len(rows) > _MAX_WRITTEN_ROWS:
        raise BadRequestError(f"Sheet '{name}': at most {_MAX_WRITTEN_ROWS} written rows")
    for position, row in enumerate(rows, start=1):
        if not isinstance(row, list) or len(row) != len(columns):
            raise BadRequestError(f"Sheet '{name}', row {position}: expected {len(columns)} values")
    return [str(c) for c in columns], rows


def _typed(value):
    """'15,979,160' or '۱۲' written as text becomes a number Excel can add up; leading-zero codes stay text."""
    if isinstance(value, str):
        number = spreadsheet._to_number(value)
        if number is not None and sum(c.isdigit() for c in value) <= 15:
            return number
    elif isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


class ReadExcelFileTool(BaseTool):
    name = "read_excel_file"
    description = (
        "Show how an Excel file made earlier in this chat was built (its sheets with their SQL or rows), so you can "
        "create a changed version with create_excel_file. Takes the file_id from the history note."
    )
    parameters = {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]}

    async def execute(self, *, db, context, conversation, file_id: str, **_: Any) -> ToolExecutionResult:
        try:
            record = await db.get(GeneratedFile, uuid.UUID(str(file_id).strip()))
        except ValueError:
            raise BadRequestError("'file_id' must be a valid UUID")
        if record is None or record.conversation_id != conversation.id:
            raise NotFoundError("No such file in this chat")
        if not context.can_use_accounting and await generated_files.needs_accounting(db, record):
            return ToolExecutionResult(text="Permission Denied: this file holds accounting data.")
        spec = json.dumps(record.spec, ensure_ascii=False)
        if len(spec) > _MAX_SPEC_CHARS:
            spec = spec[:_MAX_SPEC_CHARS] + "… (cut: too long to show; rebuild from the original source)"
        return ToolExecutionResult(text=f"{record.filename}\n{spec}")
