"""Assign PDF text-layer words to predicted cells. Centre point first, then coverage for words near a border.
Nothing is dropped: every word ends up 'inside', 'ambiguous' (covered by two cells / mostly outside its cell) or
'unassigned', and ambiguous words still go to their best cell so they can be inspected."""


def overlap(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def assign(words: list[dict], cells: list[dict]) -> dict:
    """-> {"cell_words": {cell_index: [word_index]}, "status": [..per word..], "cell_of": [..per word..]}"""
    cell_words: dict[int, list[int]] = {}
    status, cell_of = [], []
    for wi, word in enumerate(words):
        box = word["bbox"]
        area = max(1e-6, (box[2] - box[0]) * (box[3] - box[1]))
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        covered = sorted(((overlap(box, c["bbox"]) / area, i) for i, c in enumerate(cells)), reverse=True)[:2]
        inside = [i for i, c in enumerate(cells) if c["bbox"][0] <= cx <= c["bbox"][2] and c["bbox"][1] <= cy <= c["bbox"][3]]
        if inside:
            # overlapping predicted cells: the one covering most of the word wins
            best = max(inside, key=lambda i: overlap(box, cells[i]["bbox"]))
            share = overlap(box, cells[best]["bbox"]) / area
            second = covered[1][0] if len(covered) > 1 else 0.0
            kind = "ambiguous" if share < 0.6 or second > 0.35 else "inside"
        elif covered and covered[0][0] > 0.35:
            best, kind = covered[0][1], "ambiguous"
        else:
            best, kind = None, "unassigned"
        status.append(kind)
        cell_of.append(best)
        if best is not None:
            cell_words.setdefault(best, []).append(wi)
    return {"cell_words": cell_words, "status": status, "cell_of": cell_of}
