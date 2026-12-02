"""Deterministic inspection of a stored accounting result (phase 3 of the answer-quality plan).

The model only ever sees a slice of a result (RAHKARAN_DB_ROWS_TO_MODEL) and used to guess about the rest
(e.g. "the missing rows probably have no end date"). This module lets it actually verify: a column profile
over ALL fetched rows, arbitrary pages, and value counts for one column. Everything is computed in Python
over the stored rows - no SQL Server access, no SQL generation, fully deterministic.
"""

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import UserContext
from app.core.exceptions import ForbiddenError, NotFoundError
from app.features.auth.models import UserRole
from app.features.db_connector.artifacts import column_kind
from app.features.db_connector.models import DbQueryLog, DbQueryResult, QueryStatus

_MAX_PROFILE_ROWS = 5000
_MAX_VALUE_ROWS = 40
_MAX_PAGE_ROWS = 100


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "بله" if v else "خیر"
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    if isinstance(v, int):
        return f"{v:,}"
    s = str(v)
    return s if len(s) <= 60 else s[:57] + "…"


async def load_inspectable_result(
    db: AsyncSession,
    *,
    context: UserContext,
    result_id: str,
) -> tuple[list[str], list[list], int | None]:
    """Stored rows of a successful query, with the access rule of the /accounting-db routes: the log owner or an
    admin. Raises Forbidden/NotFound like the rest of the app."""
    try:
        query_id = uuid.UUID(str(result_id))
    except ValueError as exc:
        raise NotFoundError("Result not found") from exc

    log = (await db.execute(select(DbQueryLog).where(DbQueryLog.id == query_id))).scalar_one_or_none()
    if log is None:
        raise NotFoundError("Result not found")
    is_owner = log.user_id is not None and log.user_id == context.id
    is_admin = context.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN) or getattr(context, "is_superuser", False)
    if not (is_owner or is_admin):
        raise ForbiddenError("You can only inspect your own query results.")
    if log.status != QueryStatus.OK:
        raise NotFoundError("This query did not produce a result to inspect.")

    stored = (await db.execute(select(DbQueryResult).where(DbQueryResult.query_log_id == query_id))).scalar_one_or_none()
    if stored is None:
        raise NotFoundError("The stored rows of this result have expired; please run the query again.")
    return list(stored.columns), [list(r) for r in stored.rows], stored.total_rows


def profile_text(columns: list[str], rows: list[list], total_rows: int | None) -> str:
    """Compact Persian profile of every column over ALL stored rows + head/tail samples."""
    rows = rows[:_MAX_PROFILE_ROWS]
    n = len(rows)
    lines = [
        f"پروفایل کامل نتیجه (بر همهٔ {n:,} ردیف واکشی‌شده؛"
        + (f" تعداد کل واقعی: {total_rows:,}" if total_rows is not None else " تعداد کل نامشخص/نامحدود")
        + "):",
        "ستون | نوع | تهی | متمایز | min | max | جمع",
    ]
    for i, col in enumerate(columns):
        values = [r[i] if i < len(r) else None for r in rows]
        non_null = [v for v in values if v is not None]
        numeric = [v for v in non_null if isinstance(v, (int, float)) and not isinstance(v, bool)]
        kind = column_kind(col, values)
        distinct = len({str(v) for v in non_null[:5000]})
        lo = hi = total = "—"
        if numeric:
            lo, hi = _fmt(min(numeric)), _fmt(max(numeric))
            total = _fmt(int(sum(numeric)) if all(isinstance(v, int) for v in numeric) else round(sum(numeric), 2))
        lines.append(f"{col} | {kind} | {len(values) - len(non_null)} | {distinct} | {lo} | {hi} | {total}")
    head = rows[:3]
    tail = rows[-3:] if n > 6 else []
    lines.append("\nنمونهٔ ابتدای نتیجه:")
    lines += [" | ".join(_fmt(v) for v in r) for r in head]
    if tail:
        lines.append("\nنمونهٔ انتهای نتیجه:")
        lines += [" | ".join(_fmt(v) for v in r) for r in tail]
    return "\n".join(lines)


def page_text(columns: list[str], rows: list[list], offset: int, limit: int, filter_column: str | None, filter_value: str | None) -> tuple[str, int]:
    """One page of rows (optionally substring-filtered on one column). Returns (text, matched_count)."""
    if filter_column and filter_column in columns:
        idx = columns.index(filter_column)
        needle = (filter_value or "").strip()
        rows = [r for r in rows if needle in str(r[idx] if idx < len(r) else "").lower()]
    elif filter_column and filter_column not in columns:
        return f"ستون «{filter_column}» در این نتیجه وجود ندارد. ستون‌ها: {', '.join(columns)}", 0
    matched = len(rows)
    page = rows[offset:offset + limit]
    lines = [f"{matched:,} ردیف با این شرط" + (f" — صفحهٔ {offset + 1} تا {offset + len(page)}:" if page else "")]
    lines.append(" | ".join(columns))
    lines += [" | ".join(_fmt(v) for v in r) for r in page]
    if matched > offset + len(page):
        lines.append(f"(برای ادامه: offset={offset + len(page)})")
    return "\n".join(lines), matched


def value_counts_text(columns: list[str], rows: list[list], column: str) -> str:
    """Top values of one column with counts (the «چرا این تعداد با آن تعداد فرق دارد؟» tool)."""
    if column not in columns:
        return f"ستون «{column}» در این نتیجه وجود ندارد. ستون‌ها: {', '.join(columns)}"
    idx = columns.index(column)
    counts = Counter(str(r[idx]) for r in rows[:_MAX_PROFILE_ROWS])
    total = sum(counts.values())
    lines = [f"مقادیر ستون «{column}» روی {total:,} ردیف (بیشترین‌ها):", "مقدار | تعداد"]
    for value, count in counts.most_common(_MAX_VALUE_ROWS):
        lines.append(f"{_fmt(value)} | {count:,}")
    if len(counts) > _MAX_VALUE_ROWS:
        lines.append(f"(+ {len(counts) - _MAX_VALUE_ROWS} مقدار دیگر)")
    return "\n".join(lines)


def page_rows(columns: list[str], rows: list[list], offset: int, limit: int) -> tuple[list[dict], int]:
    """JSON page for the client row-pager endpoint."""
    page = rows[offset:offset + limit]
    out = [dict(zip(columns, r)) for r in page]
    return out, len(rows)
