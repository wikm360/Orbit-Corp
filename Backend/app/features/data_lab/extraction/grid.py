"""Layer 0: every cell of every sheet (hidden ones too), as read. Blocking I/O: call from a worker or a thread.

Separate from the volume report's `workbook.py` on purpose: that reader blanks rows the operator hid and stops at
400x40, both right for a quantity report and wrong for an archive that must not lose anything. The .xlsb/.xls
conversion and the PDF page readers are shared with it.
"""

import logging
import posixpath
import re
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from app.core.exceptions import BadRequestError
from app.features.data_lab.extraction.model import Rows, SheetGrid

logger = logging.getLogger(__name__)

MAX_ROWS = 2000
MAX_COLS = 120
SUPPORTED = (".xlsx", ".xlsm", ".xls", ".xlsb", ".pdf")


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    value = str(value).replace("\x00", "")
    return value if value != "" else None


def _trim(rows: Rows) -> Rows:
    while rows and all(cell is None for cell in rows[-1]):
        rows.pop()
    width = 0
    for row in rows:
        for index in range(len(row) - 1, width - 1, -1):
            if row[index] is not None:
                width = index + 1
                break
    return [row[:width] + [None] * (width - len(row)) for row in rows]


def _xlsx_hidden_rows(path: str) -> dict[str, set[int]]:
    """sheet title -> 0-based indexes of hidden rows (openpyxl's read-only mode does not expose row visibility)."""
    out: dict[str, set[int]] = {}
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    try:
        with zipfile.ZipFile(path) as zf:
            targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))}
            for sheet in ET.fromstring(zf.read("xl/workbook.xml")).iter(f"{ns}sheet"):
                target = targets.get(sheet.get(f"{rel}id"))
                if not target:
                    continue
                member = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
                hidden: set[int] = set()
                with zf.open(member) as stream:
                    for _, element in ET.iterparse(stream, events=("end",)):
                        if element.tag != f"{ns}row":
                            continue
                        row = int(element.get("r") or 0)
                        if row > MAX_ROWS:
                            break
                        if element.get("hidden") in ("1", "true"):
                            hidden.add(row - 1)
                        element.clear()
                out[sheet.get("name")] = hidden
    except Exception:
        logger.warning("Could not read the hidden rows of %s", Path(path).name)
    return out


def _read_xlsx(path: str) -> list[SheetGrid]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        hidden = _xlsx_hidden_rows(path)
        sheets = []
        for index, ws in enumerate(workbook.worksheets):
            rows = [
                [json_safe(cell) for cell in row]
                for row in ws.iter_rows(min_row=1, max_row=MAX_ROWS + 1, max_col=MAX_COLS, values_only=True)
            ]
            truncated = len(rows) > MAX_ROWS or (ws.max_column or 0) > MAX_COLS
            sheets.append(SheetGrid(index, ws.title, ws.sheet_state or "visible", _trim(rows[:MAX_ROWS]), "xlsx",
                                    hidden.get(ws.title, set()), truncated))
        return sheets
    finally:
        workbook.close()


_XLRD_VISIBILITY = {0: "visible", 1: "hidden", 2: "veryHidden"}


def _read_xls(path: str) -> list[SheetGrid]:
    import xlrd

    try:
        book = xlrd.open_workbook(path, on_demand=True, formatting_info=True)
    except Exception:
        book = xlrd.open_workbook(path, on_demand=True)
    try:
        sheets = []
        for index in range(book.nsheets):
            ws = book.sheet_by_index(index)
            row_info = getattr(ws, "rowinfo_map", {})
            rows: Rows = []
            hidden: set[int] = set()
            for r in range(min(ws.nrows, MAX_ROWS)):
                if getattr(row_info.get(r), "hidden", 0):
                    hidden.add(r)
                out: list[Any] = []
                for cell in ws.row(r)[:MAX_COLS]:
                    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        out.append(None)
                    elif cell.ctype == xlrd.XL_CELL_ERROR:
                        out.append(xlrd.error_text_from_code.get(cell.value, "#ERR"))
                    else:
                        out.append(json_safe(cell.value))
                rows.append(out)
            sheets.append(SheetGrid(index, ws.name, _XLRD_VISIBILITY.get(ws.visibility, "hidden"), _trim(rows), "xls",
                                    hidden, ws.nrows > MAX_ROWS or ws.ncols > MAX_COLS))
            book.unload_sheet(index)
        return sheets
    finally:
        book.release_resources()


_NUMBER_TOKEN = re.compile(r"\d[\d,٬]{3,}")


def _number_tokens(rows: Rows) -> set[str]:
    found: set[str] = set()
    for row in rows:
        for cell in row:
            if cell is not None:
                found.update(token.replace(",", "").replace("٬", "") for token in _NUMBER_TOKEN.findall(str(cell)))
    return found


def _read_pdf(path: str) -> list[SheetGrid]:
    """One grid per page. The cell-exact table reading is preferred; numbers only the plain-text reading sees are
    reported, because a table reader can miss what is printed outside its tables."""
    from app.features.volume_report.extraction.pdf_extractor import open_pdf_as_workbook

    sheets = []
    for index, page in enumerate(open_pdf_as_workbook(path).sheets):
        plain = [[json_safe(c) for c in row] for row in page.rows()]
        table = page.table_rows()
        warnings: list[dict[str, Any]] = []
        if table:
            rows = [[json_safe(c) for c in row] for row in table]
            missing = sorted(_number_tokens(plain) - _number_tokens(rows))
            if missing:
                warnings.append({"code": "pdf_outside_tables", "detail": f"{len(missing)} numbers seen only in page text: " + ", ".join(missing[:10])})
            source = "pdf-table"
        else:
            rows, source = plain, "pdf-text"
            warnings.append({"code": "pdf_no_table", "detail": "No table cells found; columns are guessed from text positions"})
        sheets.append(SheetGrid(index, page.name, page.visibility, _trim(rows[:MAX_ROWS]), source,
                                truncated=len(rows) > MAX_ROWS, warnings=warnings))
    return sheets


def read_grids(path: str) -> list[SheetGrid]:
    suffix = Path(path).suffix.lower()
    if suffix not in SUPPORTED:
        raise BadRequestError("Only .xls, .xlsx, .xlsm, .xlsb and .pdf files are supported.")
    try:
        if suffix == ".pdf":
            return _read_pdf(path)
        if suffix == ".xls":
            try:
                return _read_xls(path)
            except Exception as error:  # xlrd raises several unrelated types on odd files
                logger.warning("xlrd could not read %s (%s); trying converted copy", Path(path).name, error)
        if suffix in (".xlsx", ".xlsm"):
            return _read_xlsx(path)
        from app.features.documents.ingestion.converter import converted_copy

        with converted_copy(path) as converted:
            return _read_xlsx(converted)
    except BadRequestError:
        raise
    except Exception as error:
        raise BadRequestError("The file could not be read.") from error
