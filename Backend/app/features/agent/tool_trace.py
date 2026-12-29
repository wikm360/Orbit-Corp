"""Memory of the tools an earlier answer used. Tool results are not replayed (large, costly); the history only says what
was run, built from the stored `messages.steps`, so the model can run it again or refine it."""

import json

_MARKER = "[ابزارهای این پاسخ"
_FILES_MARKER = "[فایل‌های اکسل این پاسخ"
_MARKERS = (_MARKER, _FILES_MARKER)
# Tools that read data. Bookkeeping tools (memory, listings, presentation markers) say nothing worth repeating.
_DATA_TOOLS = {
    "search_knowledge_base",
    "browse_folder",
    "get_document_info",
    "read_document_pages",
    "read_entire_document",
    "view_document_page",
    "describe_spreadsheet",
    "query_spreadsheet",
    "ask_accounting_db",
    "get_volume_report",
    "budget_performance",
}
_MAX_CALLS = 8
_MAX_ARG_CHARS = 200
_MAX_SQL_CHARS = 600  # a cut query is useless to run again
_MAX_LINE_CHARS = 2000


def tools_line(steps: list[dict] | None) -> str:
    """One line for the history replay of a stored answer; the newest calls win when it gets too long. Deterministic, so
    the provider's prefix cache survives from turn to turn."""
    calls: list[str] = []
    for step in steps or []:
        if not isinstance(step, dict) or step.get("tool") not in _DATA_TOOLS:
            continue
        args = step.get("args") if isinstance(step.get("args"), dict) else {}
        shown = ", ".join(f"{key}={_value(key, args[key])}" for key in sorted(args) if args[key] not in (None, ""))
        call = f"{step['tool']}({shown})"
        if call not in calls:
            calls.append(call)

    kept: list[str] = []
    size = 0
    for call in reversed(calls[-_MAX_CALLS:]):
        size += len(call)
        if kept and size > _MAX_LINE_CHARS:
            break
        kept.insert(0, call)
    return f"{_MARKER}: {' · '.join(kept)}]" if kept else ""


def files_line(artifacts: list[dict] | None) -> str:
    """The Excel files an earlier answer delivered, so «همان فایل» can be opened and changed."""
    files = [
        f"{a.get('filename')} (file_id: {a.get('file_id')})"
        for a in artifacts or []
        if isinstance(a, dict) and a.get("type") == "generated_file"
    ]
    return f"{_FILES_MARKER}: {'، '.join(files)}]" if files else ""


def _value(key: str, value: object) -> str:
    limit = _MAX_SQL_CHARS if key == "sql" else _MAX_ARG_CHARS
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit] + "…"
    return json.dumps(text, ensure_ascii=False) if isinstance(value, str) else text


class ToolLineFilter:
    """Stream filter: a model may imitate the history note in its own answer; that line never reaches the user."""

    def __init__(self) -> None:
        self._held = ""
        self._dropping = False

    def feed(self, delta: str) -> str:
        text = self._held + delta
        self._held = ""
        shown = ""
        while text:
            if self._dropping:
                end = text.find("\n")
                if end < 0:
                    return shown
                self._dropping = False
                text = text[end + 1 :]
                continue
            start = min((i for i in (text.find(m) for m in _MARKERS) if i >= 0), default=-1)
            if start >= 0:
                shown += text[:start]
                text = text[start:]
                self._dropping = True
                continue
            # Hold back a tail that may turn out to be the start of the marker.
            longest = max(len(m) for m in _MARKERS) - 1
            keep = next(
                (n for n in range(min(longest, len(text)), 0, -1) if any(m.startswith(text[-n:]) for m in _MARKERS)), 0
            )
            shown += text[: len(text) - keep]
            self._held = text[len(text) - keep :]
            break
        return shown

    def finish(self) -> str:
        held, self._held = self._held, ""
        return held
