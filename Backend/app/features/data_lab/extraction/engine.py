"""Turns a file into sheets: kind, project, basis, blocks, records and coverage. Pure and blocking (no DB)."""

import logging
import re
from pathlib import Path

from app.features.data_lab.extraction import coverage, evm, expense, income, reference
from app.features.data_lab.extraction.grid import read_grids
from app.features.data_lab.extraction.model import Block, Sheet, SheetGrid, label, text

logger = logging.getLogger(__name__)

EXTRACTOR_VERSION = "1.0"

_PLANNED_WORDS = tuple(label(w) for w in ("پیش بینی", "بیش بینی", "برنامه ای", "برنامه"))
# Order matters: an expense sheet also mentions «درآمد فروش», and «Vlookups» mentions everything.
_KINDS = (
    ("reference", reference.is_reference_sheet, reference.extract_reference),
    ("evm", evm.is_evm_sheet, evm.extract_evm),
    ("expense", expense.is_expense_sheet, expense.extract_expense),
    ("income", income.is_income_sheet, income.extract_income),
)
_TITLE_WORDS = ("گزارش", "شرکت", "درآمد صورت", "درآمد تعدیل", "درآمد از", "هزینه از")
_NAME_NOISE = tuple(label(w) for w in (
    "گزارش", "هزینه ها", "هزینه", "هرینه", "درآمد", "صورت وضعیت", "تعدیل", "برنامه ای", "برنامه", "پیش بینی",
    "بیش بینی", "هفتگی", "ماهانه", "پروژه", "کارگاه",
))
_PAGE = re.compile(r"\(?\s*صفحه\s*\d*\s*\)?")
_DATES = re.compile(
    r"(?:(?:از\s*)?تاریخ|از|الی|تا|مورخ)?\s*1[34]\d\d\s*/\s*\d{1,2}\s*/\s*\d{1,2}"
    r"|(?:\b\d{1,2}\s*)?(?:فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)\s*ماه(?:\s*1[34]\d\d)?"
    r"|(?<!\S)(?:تاریخ|الی|از)(?!\S)"
)
_NAME_GLUED = tuple(label(w) for w in ("درآمد", "درامد"))
_GENERIC_NAME = re.compile(r"^(?:p|page|sheet|صفحه)?\s*[\d\s\-_.]*$", re.IGNORECASE)
_PROJECT_IN_TITLE = re.compile(r"(?:پروژه|کارگاه)\s+(.{2,60}?)(?=\s*(?:از تاریخ|از\s+\d|مورخ|در تاریخ|هفته|ماه\s|\(|\d{2,4}\s*/|$))")


def is_planned(*names: str) -> bool:
    words = " ".join(label(n) for n in names if n)
    return any(w in words for w in _PLANNED_WORDS)


def _titles(sheet: Sheet) -> list[str]:
    out = []
    for r in range(min(4, sheet.n_rows)):
        out.extend(text(c) for c in sheet.rows[r] if isinstance(c, str) and ("هزینه" in c or "هرینه" in c or "درآمد" in c))
    return out[:4]


def clean_project_name(raw: str) -> str | None:
    """«هزینه خاش (صفحه 9)» -> «خاش». PDF pages are named by their title line, dates and all."""
    name = label(raw)
    name = _PAGE.sub(" ", name)
    name = _DATES.sub(" ", name)
    if _GENERIC_NAME.match(name):
        return None
    for word in _NAME_GLUED:  # also typed without a space: «درآمدخاش»
        name = name.replace(word, " ")
    for word in _NAME_NOISE:
        name = re.sub(rf"(?<!\S){re.escape(word)}(?!\S)", " ", name)
    name = re.sub(r"\b1[34]\d\d\b|[()\-_./]+|\b\d{1,2}\b", " ", name)
    name = " ".join(name.split())
    return name if len(name) >= 2 else None


def project_name(sheet: Sheet, kind: str) -> str | None:
    """A sheet belongs to one project: taken from its name («هزینه خاش»), else from its title line."""
    if kind not in ("expense", "income"):
        return None
    name = clean_project_name(sheet.grid.name)
    if name:
        return name
    for title in _titles(sheet):
        match = _PROJECT_IN_TITLE.search(label(title))
        if match:
            name = clean_project_name(match.group(1))
            if name:
                return name
    return None


def _claim_titles(sheet: Sheet) -> None:
    """The heading lines of a sheet (company, report title, period) are understood by definition."""
    cells = [(r, c) for r in range(min(4, sheet.n_rows)) for c, value in enumerate(sheet.rows[r])
             if isinstance(value, str) and any(w in value for w in _TITLE_WORDS)]
    if not cells:
        return
    block = sheet.block("title", *cells[0])
    for r, c in cells:
        sheet.claim(r, c)
        block.grow(r, c)


def _whole_sheet(sheet: Sheet, kind: str, note: str) -> Block:
    width = max((len(r) for r in sheet.rows), default=1)
    return Block(kind, 0, 0, max(sheet.n_rows - 1, 0), max(width - 1, 0), status="ignored", note=note)


def extract_sheet(grid: SheetGrid, filename: str = "", continues: Sheet | None = None) -> tuple[Sheet, dict]:
    """`continues` is the previous PDF page when its table (income or expense) may run onto this one."""
    sheet = Sheet(grid)
    info = {"kind": "empty", "status": "ignored", "reason": None, "project": None, "basis": "actual", "coverage": {}}
    if not any(c is not None for row in grid.rows for c in row):
        info["reason"] = "شیت خالی است"
        return sheet, info

    kind, extractor = "other", None
    for name, detect, extract in _KINDS:
        if detect(sheet):
            kind, extractor = name, extract
            break
    if extractor is None and continues is not None:
        if income.is_continuation(sheet, continues):
            kind, extractor = "income", lambda page: income.extract_continuation(page, continues)
        elif expense.is_continuation(sheet, continues):
            kind, extractor = "expense", lambda page: expense.extract_continuation(page, continues)
    info["kind"] = kind
    info["basis"] = "planned" if is_planned(grid.name, Path(filename).stem, *([] if kind == "evm" else _titles(sheet))) else "actual"
    info["project"] = project_name(sheet, kind)

    if grid.is_hidden:
        # Kept (and viewable) but not turned into facts: hidden sheets hold old or draft versions.
        sheet.blocks.append(_whole_sheet(sheet, "hidden_sheet", "شیت در فایل مخفی است"))
        info["reason"] = "شیت مخفی"
        return sheet, info

    if label("تجمعی") in label(grid.name):
        # Running daily logs kept beside the weekly sheets: the same money again, so it never becomes facts.
        sheet.blocks.append(_whole_sheet(sheet, "cumulative_log", "دفتر تجمعی؛ برای جلوگیری از دوبارشماری حساب نشده است"))
        info.update(kind="cumulative", reason="دفتر تجمعی", project=None)
        return sheet, info

    info["status"] = "extracted"
    _claim_titles(sheet)
    if extractor is not None:
        try:
            extractor(sheet)
        except Exception as error:  # one broken sheet must not lose the rest of the file
            logger.exception("Data-lab extractor %s failed on %s / %s", kind, filename, grid.name)
            sheet.records.clear()
            sheet.claimed.clear()
            sheet.blocks = [Block(kind, 0, 0, max(sheet.n_rows - 1, 0), 0, status="failed", note=str(error)[:200])]
            info.update(status="failed", reason=str(error)[:300])
    info["coverage"] = coverage.finalize(sheet)
    if extractor is None:
        info.update(status="unknown", reason="قالب این شیت شناخته نشد")
    if grid.truncated:
        sheet.warn("truncated", "The sheet is larger than the read limit; the rest was not read")
    return sheet, info


def extract_grids(grids: list[SheetGrid], filename: str) -> list[tuple[Sheet, dict]]:
    out: list[tuple[Sheet, dict]] = []
    previous: Sheet | None = None
    chains: list[list[tuple[Sheet, dict]]] = []  # expense sheets printed over several PDF pages
    for grid in grids:
        sheet, info = extract_sheet(grid, filename, continues=previous)
        paged = grid.source.startswith("pdf") and info["status"] == "extracted"
        if paged and info["kind"] == "expense":
            if sheet.meta.get("continuation"):
                head_sheet, head = chains[-1][0]
                info.update(project=head["project"], basis=head["basis"], reason=f"ادامه‌ی «{head_sheet.grid.name}»")
                chains[-1].append((sheet, info))
            else:
                chains.append([(sheet, info)])
        previous = sheet if paged and info["kind"] in ("income", "expense") else None
        if info["kind"] == "income" and previous is not None and info["project"] is None:
            info["project"] = next((i["project"] for _, i in reversed(out) if i["kind"] == "income"), None)
        out.append((sheet, info))
    for chain in chains:
        if len(chain) > 1:
            expense.reconcile_pages([sheet for sheet, _ in chain])
    return out


def extract_file(path: str, filename: str | None = None) -> list[tuple[Sheet, dict]]:
    return extract_grids(read_grids(path), filename or Path(path).name)
