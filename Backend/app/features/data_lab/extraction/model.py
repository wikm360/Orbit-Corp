"""Shared structures of the data-lab extraction. Pure (no DB): a sheet grid goes in, blocks + records come out.

Every extractor *claims* the cells it understood; whatever stays unclaimed ends up in an `unknown` block
(see `coverage.py`), so nothing in a file can be dropped without a trace.
"""

import hashlib
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.features.volume_report.extraction.normalize import light_clean, normalize_text, parse_amount, parse_quantity

Rows = list[list[Any]]


@dataclass
class SheetGrid:
    index: int
    name: str
    visibility: str  # visible | hidden | veryHidden
    rows: Rows
    source: str  # xlsx | xls | pdf-table | pdf-text
    hidden_rows: set[int] = field(default_factory=set)  # 0-based
    truncated: bool = False
    warnings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def is_hidden(self) -> bool:
        return self.visibility != "visible"


@dataclass
class Block:
    kind: str
    r0: int
    c0: int
    r1: int
    c1: int
    status: str = "extracted"  # extracted | ignored | unknown | failed
    note: str = ""
    fingerprint: str = ""
    declared_total: Decimal | None = None
    computed_total: Decimal | None = None
    check: str = "none"  # reconciled | mismatch | no_total | none

    def grow(self, r: int, c: int) -> None:
        self.r0, self.r1 = min(self.r0, r), max(self.r1, r)
        self.c0, self.c1 = min(self.c0, c), max(self.c1, c)


@dataclass
class Record:
    dataset: str  # machine | contractor | cost_item | total | evm | income | note | rate
    row: int
    c0: int
    c1: int
    data: dict[str, Any]
    block: Block | None = None
    flags: list[str] = field(default_factory=list)


_RANGE_TOLERANCE = Decimal("0.005")


def close(a: Decimal, b: Decimal, tolerance: Decimal = _RANGE_TOLERANCE) -> bool:
    """Relative equality used by every reconciliation (0.5 % unless told otherwise; 1 rial absolute floor)."""
    return abs(a - b) <= max(Decimal(1), abs(b) * tolerance)


def label(value: Any) -> str:
    """Comparison form of a header/label cell."""
    if value is None:
        return ""
    return normalize_text(value if isinstance(value, str) else str(value))


def text(value: Any) -> str:
    """Display form of a cell: letters/digits unified, punctuation kept. Whole floats lose their ".0"."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return light_clean(value)


def number(value: Any) -> Decimal | None:
    try:
        return parse_quantity(value)
    except ArithmeticError:  # absurdly long digit runs (glued PDF cells) do not fit a Decimal quantum
        return None


def money(value: Any) -> Decimal | None:
    try:
        return parse_amount(value)
    except ArithmeticError:
        return None


def is_meaningful(value: Any) -> bool:
    """Worth accounting for: not empty, not a template zero, not a lone dash."""
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, (int, float, Decimal)):
        return value != 0
    stripped = str(value).strip()
    if stripped in ("", "-", "—", "ـ", "0"):
        return False
    parsed = money(stripped)
    return parsed is None or parsed != 0


def fingerprint(labels: Iterable[str]) -> str:
    """Identity of a layout: the header labels in order (digits removed so a year in a header does not change it)."""
    joined = "|".join(re.sub(r"\d+", "", item).strip() for item in labels if item)
    return hashlib.sha1(joined.encode()).hexdigest()[:12]


class Sheet:
    """Working state of one sheet while extractors run over it."""

    def __init__(self, grid: SheetGrid):
        self.grid = grid
        self.rows = grid.rows
        self.blocks: list[Block] = []
        self.records: list[Record] = []
        self.claimed: set[tuple[int, int]] = set()
        self.warnings: list[dict[str, Any]] = list(grid.warnings)
        self.meta: dict[str, Any] = {}
        self._labels: list[list[str]] | None = None

    # ---- reading ---------------------------------------------------------------------------------------------

    @property
    def n_rows(self) -> int:
        return len(self.rows)

    @property
    def labels(self) -> list[list[str]]:
        """Normalized text of every string cell ("" for numbers/empty, and for hidden rows)."""
        if self._labels is None:
            self._labels = [
                ["" if index in self.grid.hidden_rows or not isinstance(cell, str) else normalize_text(cell) for cell in row]
                for index, row in enumerate(self.rows)
            ]
        return self._labels

    def value(self, r: int, c: int) -> Any:
        if r < 0 or r >= len(self.rows) or r in self.grid.hidden_rows:
            return None
        row = self.rows[r]
        return row[c] if 0 <= c < len(row) else None

    def lab(self, r: int, c: int) -> str:
        if 0 <= r < len(self.rows) and 0 <= c < len(self.labels[r]):
            return self.labels[r][c]
        return ""

    def width(self, r: int) -> int:
        return len(self.rows[r]) if 0 <= r < len(self.rows) else 0

    def find(self, *words: str, rows: range | None = None) -> Iterator[tuple[int, int]]:
        """Cells whose label contains ALL words."""
        wanted = [normalize_text(w) for w in words]
        for r in rows if rows is not None else range(self.n_rows):
            if not 0 <= r < self.n_rows:
                continue
            for c, lab in enumerate(self.labels[r]):
                if lab and all(w in lab for w in wanted):
                    yield r, c

    def col_of(self, r: int, *words: str, start: int = 0, end: int | None = None) -> int | None:
        """First column of row `r` whose label contains ALL words. Spaces are ignored: PDF text prints «شر ح»."""
        wanted = [normalize_text(w).replace(" ", "") for w in words]
        stop = self.width(r) if end is None else min(end, self.width(r))
        for c in range(max(start, 0), stop):
            lab = self.lab(r, c).replace(" ", "")
            if lab and all(w in lab for w in wanted):
                return c
        return None

    # ---- writing ---------------------------------------------------------------------------------------------

    def claim(self, r: int, c0: int, c1: int | None = None) -> None:
        for c in range(c0, (c0 if c1 is None else c1) + 1):
            self.claimed.add((r, c))

    def block(self, kind: str, r: int, c: int, **kwargs: Any) -> Block:
        item = Block(kind=kind, r0=r, c0=c, r1=r, c1=c, **kwargs)
        self.blocks.append(item)
        return item

    def add(self, dataset: str, block: Block | None, row: int, c0: int, c1: int, data: dict[str, Any], flags: list[str] | None = None) -> Record:
        record = Record(dataset=dataset, row=row, c0=c0, c1=c1, data=data, block=block, flags=flags or [])
        self.records.append(record)
        if block is not None:
            block.grow(row, c0)
            block.grow(row, c1)
        return record

    def warn(self, code: str, detail: str) -> None:
        self.warnings.append({"code": code, "detail": detail})
