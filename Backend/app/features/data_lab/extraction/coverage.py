"""The coverage ledger: every meaningful cell of a sheet ends up in exactly one kind of block.

What no extractor claimed is grouped into connected `unknown` regions, so "we did not understand this" is a visible
row in the lab instead of silently missing data.
"""

from app.features.data_lab.extraction.model import Block, Sheet, is_meaningful, text

_GAP = 2  # cells this close (rows and columns) belong to the same unknown region
_PREVIEW = 160


def _regions(cells: set[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    remaining = set(cells)
    regions = []
    while remaining:
        seed = remaining.pop()
        region, stack = [seed], [seed]
        while stack:
            r, c = stack.pop()
            for dr in range(-_GAP, _GAP + 1):
                for dc in range(-_GAP, _GAP + 1):
                    neighbour = (r + dr, c + dc)
                    if neighbour in remaining:
                        remaining.remove(neighbour)
                        region.append(neighbour)
                        stack.append(neighbour)
        regions.append(region)
    return sorted(regions, key=min)


def _bounds(cells: list[tuple[int, int]]) -> tuple[int, int, int, int]:
    rows, cols = [r for r, _ in cells], [c for _, c in cells]
    return min(rows), min(cols), max(rows), max(cols)


def finalize(sheet: Sheet) -> dict:
    """Adds `ignored` (hidden rows) and `unknown` blocks; returns the sheet's cell counts."""
    meaningful = {(r, c) for r, row in enumerate(sheet.rows) for c, value in enumerate(row) if is_meaningful(value)}
    hidden = {cell for cell in meaningful if cell[0] in sheet.grid.hidden_rows}
    claimed = (meaningful - hidden) & sheet.claimed
    unknown = meaningful - hidden - claimed
    if hidden:
        r0, c0, r1, c1 = _bounds(list(hidden))
        sheet.blocks.append(Block("hidden_rows", r0, c0, r1, c1, status="ignored",
                                  note=f"{len({r for r, _ in hidden})} ردیف را تهیه‌کننده مخفی کرده است"))
    for region in _regions(unknown):
        r0, c0, r1, c1 = _bounds(region)
        preview = " | ".join(text(sheet.rows[r][c]) for r, c in sorted(region)[:12])[:_PREVIEW]
        # A lone number or two next to a table is a scratch calculation; words make it worth a look.
        sheet.blocks.append(Block("unknown", r0, c0, r1, c1, status="unknown", note=preview))
    return {"cells": len(meaningful), "extracted": len(claimed), "ignored": len(hidden), "unknown": len(unknown)}
