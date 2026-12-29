"""Excel files the assistant builds for a chat: workbook writing, storage and who may download one."""

import io
import math
import re
import uuid
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.features.chat.models import GeneratedFile, Message

settings = get_settings()

_MAX_EXACT_INT = 10**15  # Excel keeps 15 significant digits: longer numbers (accounts, ids) must stay text
_PERSIAN = re.compile(r"[\u0600-\u06FF]")
_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_BAD_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def file_path(file_id: uuid.UUID) -> Path:
    return Path(settings.upload_dir) / "generated" / f"{file_id}.xlsx"


def safe_filename(name: str) -> str:
    stem = _BAD_FILE_CHARS.sub(" ", str(name)).strip(" .")
    if stem.lower().endswith(".xlsx"):
        stem = stem[:-5].strip(" .")
    return f"{stem[:120] or 'file'}.xlsx"


def safe_sheet_name(name: str, taken: set[str]) -> str:
    base = _BAD_SHEET_CHARS.sub(" ", str(name)).strip(" '")[:31] or "Sheet"
    candidate, number = base, 2
    while candidate.lower() in taken:
        suffix = f" ({number})"
        candidate, number = base[: 31 - len(suffix)] + suffix, number + 1
    taken.add(candidate.lower())
    return candidate


def _value(value):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) < _MAX_EXACT_INT else str(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return ILLEGAL_CHARACTERS_RE.sub("", str(value))[:32767]


def build_workbook(sheets: list[tuple[str, list[str], list[list]]]) -> bytes:
    """`(sheet name, headers, rows)` per sheet -> xlsx bytes with a styled, frozen, filterable header."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    header_fill = PatternFill("solid", fgColor="E4F2F1")
    for name, headers, rows in sheets:
        sheet = workbook.create_sheet(name)
        widths = [len(str(h)) for h in headers]
        for row_number, row in enumerate([headers, *rows], start=1):
            for index, raw in enumerate(row):
                value = _value(raw)
                if value is None:
                    continue
                cell = sheet.cell(row=row_number, column=index + 1, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"  # never a formula, whatever the text starts with
                elif not isinstance(value, bool) and abs(value) >= 10000:  # years and small codes stay plain
                    cell.number_format = "#,##0" if float(value).is_integer() else "#,##0.##"
                if row_number <= 200:
                    widths[index] = max(widths[index], len(str(value)))
        for index, width in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = min(max(width + 4, 10), 60)
            head = sheet.cell(row=1, column=index)
            head.font = Font(bold=True)
            head.fill = header_fill
            head.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
        sheet.sheet_view.rightToLeft = any(_PERSIAN.search(str(v)) for row in [headers, *rows[:20]] for v in row if v)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def chat_has_financial_messages(db: AsyncSession, conversation_id: uuid.UUID) -> bool:
    found = await db.execute(
        select(Message.id).where(Message.conversation_id == conversation_id, Message.contains_financial.is_(True)).limit(1)
    )
    return found.first() is not None


async def needs_accounting(db: AsyncSession, file: GeneratedFile) -> bool:
    """True when the figures in the file may come from the accounting database: the chat already had such data when it
    was made, or the reply that delivered it (saved after the file) turned out to carry some."""
    if file.requires_accounting:
        return True
    found = await db.execute(
        select(Message.id)
        .where(
            Message.conversation_id == file.conversation_id,
            Message.contains_financial.is_(True),
            Message.artifacts.contains([{"file_id": str(file.id)}]),
        )
        .limit(1)
    )
    return found.first() is not None
