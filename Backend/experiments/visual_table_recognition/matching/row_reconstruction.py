"""Cell text and table grid from assigned words.

PyMuPDF returns each word already in logical order (Persian letters right to left, "C16" left to right) and numbers the
words of a line in reading order, so the logical order is taken from (block, line, word) inside one PDF line; separate
PDF lines that share a visual line are ordered right to left. Geometric order is never used to reverse characters."""

from matching.word_cell_assignment import assign


def visual_lines(words: list[dict]) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["bbox"][1] + w["bbox"][3]) / 2):
        cy = (word["bbox"][1] + word["bbox"][3]) / 2
        height = word["bbox"][3] - word["bbox"][1]
        if lines and cy - lines[-1][0]["_cy"] <= max(2.0, height * 0.45):
            lines[-1].append(word)
        else:
            lines.append([word])
        word["_cy"] = cy
    return lines


def cell_text(words: list[dict]) -> str:
    out = []
    for line in visual_lines(words):
        segments: dict[tuple, list[dict]] = {}
        for word in line:
            segments.setdefault((word["block"], word["line"]), []).append(word)
        ordered = sorted(segments.values(), key=lambda seg: -max(w["bbox"][2] for w in seg))
        out.append(" ".join(w["text"] for seg in ordered for w in sorted(seg, key=lambda w: w["word"])))
    return " ".join(out)


def build_grid(table: dict, words: list[dict]) -> dict:
    """-> {"rows": [[text per column, RIGHTMOST first]], "row_y": [(top,bottom)], "assignment": ...}"""
    words = [dict(w) for w in words]
    cells = table["cells"]
    result = assign(words, cells)
    n_cols = max((c["column_id"] + c["column_span"] for c in cells), default=0)
    row_ids = sorted({c["row_id"] for c in cells})
    position = {r: i for i, r in enumerate(row_ids)}
    grid = [[None] * n_cols for _ in row_ids]
    extent = [[1e9, -1e9] for _ in row_ids]
    for ci, cell in enumerate(cells):
        r = position[cell["row_id"]]
        if cell["row_span"] == 1:
            extent[r] = [min(extent[r][0], cell["bbox"][1]), max(extent[r][1], cell["bbox"][3])]
        members = [words[i] for i in result["cell_words"].get(ci, [])]
        if members:
            column = n_cols - 1 - cell["column_id"]
            text = cell_text(members)
            grid[r][column] = f"{grid[r][column]} {text}" if grid[r][column] else text
    return {"rows": grid, "row_y": [tuple(e) if e[0] < e[1] else None for e in extent], "assignment": result}
