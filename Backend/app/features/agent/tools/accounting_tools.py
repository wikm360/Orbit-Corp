import re
import time
from typing import Any

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.core.exceptions import ForbiddenError
from app.features.agent.schemas import ToolExecutionResult
from app.features.agent.tools.base import BaseTool
from app.features.chat.models import Conversation, ConversationType
from app.features.db_connector import computer, inspector, service as db_connector_service
from app.features.db_connector.artifacts import build_sql_result_artifact, column_kind

# Engine reads this marker artifact type out of a tool result and applies the role to the matching
# sql_result artifact (it never reaches the client).
ROLE_MARKER_TYPE = "sql_result_role"
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{16,64}$")


def _accounting_allowed(context: UserContext | None, conversation: Conversation | None) -> bool:
    # Only for users holding accounting access, and never in a group chat: the reply is broadcast to every
    # member, including people without that access.
    return (
        context is not None
        and context.can_use_accounting
        and not (conversation is not None and conversation.type == ConversationType.PROJECT_GROUP)
    )


class AskAccountingDbTool(BaseTool):
    name = "ask_accounting_db"
    description = (
        "Query the company's official Rahkaran accounting and financial database. "
        "Covers general ledger, financial statements, trial balances, vouchers, contracts & claims, "
        "counterparty balances (vendors, customers), payroll & monthly salaries, employees, insurance policies, "
        "cheques, aged balances and duplicate tafsilis, fixed assets, bank accounts, and loans/guarantees. "
        "Use this tool whenever a question asks about company financials, project costs, contract values, payroll, "
        "employee counts, or account balances. The exact SQL and the full result table are shown to the user "
        "automatically with your reply, so do not repeat the table; summarise it and quote figures exactly as returned. "
        "You may run several queries for one question (e.g. explore, then refine); every result arrives with a "
        "query_id - when a result IS the answer table the user asked for, mark it with present_accounting_result."
    )
    parameters = {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": (
                    "A self-contained question in Persian about accounting, financial figures, contracts, or payroll. "
                    "Include every name, period and contract needed (resolve references like 'and last year?' from the chat first)."
                ),
            }
        },
        "required": ["question"],
    }

    def is_available_for(self, context: UserContext | None = None, conversation: Conversation | None = None) -> bool:
        return _accounting_allowed(context, conversation)

    async def execute(
        self,
        *,
        db,
        context: UserContext,
        conversation: Conversation,
        question: str,
        **_: Any,
    ) -> ToolExecutionResult:
        if not context.can_use_accounting:
            raise ForbiddenError("Accounting access is required to query the accounting database.")
        if conversation.type == ConversationType.PROJECT_GROUP:
            raise ForbiddenError("The accounting database cannot be queried in a group chat.")

        answer = await db_connector_service.run_accounting_query(
            db,
            question=question,
            user_id=context.id,
            conversation_id=conversation.id,
            include_sql_in_text=False,
        )
        return ToolExecutionResult(text=answer.text, artifacts=[answer.artifact] if answer.artifact else [])


class PresentAccountingResultTool(BaseTool):
    name = "present_accounting_result"
    description = (
        "Mark which ask_accounting_db result is THE answer table for the user (its card opens highlighted; the "
        "other queries of this turn collapse as sources). Call it AFTER the ask_accounting_db call whose query_id "
        "you are marking, BEFORE your final prose - exactly once per question, for the result that directly answers "
        "it (not for exploratory queries). result_id is that result's query_id."
    )
    parameters = {
        "type": "object",
        "properties": {
            "result_id": {
                "type": "string",
                "description": "The query_id of the ask_accounting_db result that is the final answer table.",
            },
            "title": {
                "type": "string",
                "description": "Short Persian title for the answer card, e.g. «بیمه‌نامه‌های منقضی ماشین‌آلات».",
            },
            "note": {
                "type": "string",
                "description": "One short line with the definition/assumption behind the table (e.g. ملاک انقضا، بازه).",
            },
        },
        "required": ["result_id"],
    }

    def is_available_for(self, context: UserContext | None = None, conversation: Conversation | None = None) -> bool:
        return _accounting_allowed(context, conversation)

    async def execute(
        self,
        *,
        db,
        context: UserContext,
        conversation: Conversation,
        result_id: str,
        title: str | None = None,
        note: str | None = None,
        **_: Any,
    ) -> ToolExecutionResult:
        if not context.can_use_accounting:
            raise ForbiddenError("Accounting access is required.")
        if conversation.type == ConversationType.PROJECT_GROUP:
            raise ForbiddenError("The accounting database cannot be queried in a group chat.")
        if not _UUID_RE.fullmatch(result_id or ""):
            return ToolExecutionResult(
                text="result_id نامعتبر است؛ result_id همان query_id‌ای است که نتیجه‌ی ask_accounting_db به تو داد."
            )
        # The engine consumes this marker artifact: it flips the matching sql_result's role to "final" and
        # re-streams the updated artifact to the client. It is never stored or sent as-is.
        marker = {"type": ROLE_MARKER_TYPE, "result_id": result_id, "title": title, "note": note}
        return ToolExecutionResult(
            text=(
                "جدول به‌عنوان «پاسخ نهایی» علامت خورد. حالا پاسخ متنی کوتاه را بنویس: تعریف/فرض را بگو، اعداد را عیناً نقل کن و جدول را تکرار نکن."
                if title or note
                else "جدول به‌عنوان «پاسخ نهایی» علامت خورد. حالا پاسخ متنی کوتاه را بنویس و جدول را تکرار نکن."
            ),
            artifacts=[marker],
        )


class InspectAccountingResultTool(BaseTool):
    name = "inspect_accounting_result"
    description = (
        "Inspect the FULL stored result of an ask_accounting_db call you made in this conversation (result_id = its "
        "query_id). You only saw a slice of the rows; this tool verifies the rest deterministically - use it before "
        "claiming patterns or explaining counts that don't add up. Actions: 'profile' = per-column stats over all "
        "rows (nulls, distinct, min/max/sum, head/tail samples - the default first step); 'rows' = one page of rows "
        "(offset/limit, optional filter_column + filter_value substring); 'values' = value counts of one column "
        "(column=...). Text only, no new SQL."
    )
    parameters = {
        "type": "object",
        "properties": {
            "result_id": {
                "type": "string",
                "description": "The query_id of the ask_accounting_db result to inspect.",
            },
            "action": {
                "type": "string",
                "enum": ["profile", "rows", "values"],
                "description": "profile (default) = column stats over all rows; rows = one page; values = counts of one column.",
            },
            "offset": {"type": "integer", "description": "rows action: first row index (default 0)."},
            "limit": {"type": "integer", "description": "rows action: rows per page, max 100 (default 30)."},
            "column": {"type": "string", "description": "values action: column name to count values of."},
            "filter_column": {"type": "string", "description": "rows action: column to substring-filter on."},
            "filter_value": {"type": "string", "description": "rows action: substring to filter for (case-insensitive)."},
        },
        "required": ["result_id"],
    }

    def is_available_for(self, context: UserContext | None = None, conversation: Conversation | None = None) -> bool:
        return _accounting_allowed(context, conversation)

    async def execute(
        self,
        *,
        db,
        context: UserContext,
        conversation: Conversation,
        result_id: str,
        action: str = "profile",
        offset: int = 0,
        limit: int = 30,
        column: str | None = None,
        filter_column: str | None = None,
        filter_value: str | None = None,
        **_: Any,
    ) -> ToolExecutionResult:
        if not context.can_use_accounting:
            raise ForbiddenError("Accounting access is required.")
        if conversation.type == ConversationType.PROJECT_GROUP:
            raise ForbiddenError("The accounting database cannot be queried in a group chat.")

        columns, rows, total_rows = await inspector.load_inspectable_result(db, context=context, result_id=result_id)
        offset = max(0, int(offset or 0))
        limit = min(100, max(1, int(limit or 30)))
        if action == "rows":
            text, _matched = inspector.page_text(columns, rows, offset, limit, filter_column, filter_value)
        elif action == "values":
            text = inspector.value_counts_text(columns, rows, column or "")
        else:
            text = inspector.profile_text(columns, rows, total_rows)
        return ToolExecutionResult(text=text + "\n\n(این اعداد عیناً از ردیف‌های ذخیره‌شده‌ی همان کوئری محاسبه شده - می‌توانی بدون تحقیق بیشتر به آن‌ها استناد کنی.)")


def _column_sums(columns: list[str], rows: list[list]) -> dict[str, Any]:
    """Exact sums of the money-kind columns over ALL given rows (Decimal arithmetic, ints for Rial)."""
    from decimal import Decimal

    sums: dict[str, Any] = {}
    for i, name in enumerate(columns):
        if len(sums) >= 6 or column_kind(name, [r[i] for r in rows if i < len(r)]) != "money":
            continue
        total = Decimal(0)
        seen = False
        for r in rows:
            value = r[i] if i < len(r) else None
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total += Decimal(str(value))
                seen = True
        if seen:
            sums[name] = int(total) if total == total.to_integral_value() else float(total)
    return sums


class ComputeAccountingResultTool(BaseTool):
    name = "compute_accounting_result"
    description = (
        "Compute over the FULL stored result of an ask_accounting_db call (result_id = its query_id) WITHOUT a new "
        "SQL query: filter rows, add derived columns, group + aggregate (exact sums), join or diff two results. "
        "Deterministic, exact Rial arithmetic; the outcome appears as a NEW result card the user can open, and it can "
        "be marked with present_accounting_result like any other result. Expressions are small T-SQL snippets "
        "(parsed and whitelisted - columns of the result, + - * /, comparisons, AND/OR/NOT, LIKE, IS NOT NULL, "
        "ABS/ROUND/COALESCE/ISNULL/NULLIF; aggregates only in `aggregates`). Examples: group_by=[project_name], "
        "aggregates=[\"sum(amount) AS total\", \"count(*) AS n\"]; derive=[\"net = debit - credit\"]; "
        "ratio: aggregates=[\"sum(cost) / nullif(sum(revenue), 0) AS ratio\"]. One operation per call."
    )
    parameters = {
        "type": "object",
        "properties": {
            "result_id": {
                "type": "string",
                "description": "The query_id of the ask_accounting_db result to compute over.",
            },
            "filter": {
                "type": "string",
                "description": "Boolean expression over the result's columns, e.g. net_debit > 0 AND counterparty_name LIKE N'%ملت%'.",
            },
            "derive": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Row-level columns to add, each 'name = expression' (no aggregates), e.g. net = debit - credit.",
            },
            "group_by": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Column names to group by (without aggregates: distinct rows).",
            },
            "aggregates": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Per-group expressions containing sum/count/avg/min/max, e.g. 'sum(amount) AS total', 'sum(cost) / nullif(sum(revenue), 0) AS ratio'.",
            },
            "mode": {
                "type": "string",
                "enum": ["compute", "join", "diff"],
                "description": "compute (default) = filter/derive/group+aggregate on result_id; join = bring columns of second_result_id over; diff = numeric comparison of two results on key columns.",
            },
            "second_result_id": {
                "type": "string",
                "description": "join/diff: the query_id of the second ask_accounting_db result.",
            },
            "on": {
                "type": "array",
                "items": {"type": "string"},
                "description": "join/diff: key column name(s) matching rows between the two results.",
            },
            "join_type": {"type": "string", "enum": ["inner", "left"], "description": "join: default left."},
            "take": {
                "type": "array",
                "items": {"type": "string"},
                "description": "join: columns to bring from the second result (default: all except the keys).",
            },
            "columns": {
                "type": "array",
                "items": {"type": "string"},
                "description": "diff: column names of the FIRST result to compare (default: names common to both).",
            },
            "columns_second": {
                "type": "array",
                "items": {"type": "string"},
                "description": "diff: aligned column names of the SECOND result when they differ from the first (same order as columns).",
            },
        },
        "required": ["result_id"],
    }

    def is_available_for(self, context: UserContext | None = None, conversation: Conversation | None = None) -> bool:
        return _accounting_allowed(context, conversation)

    async def execute(
        self,
        *,
        db,
        context: UserContext,
        conversation: Conversation,
        result_id: str,
        mode: str = "compute",
        second_result_id: str | None = None,
        filter: str | None = None,  # noqa: A002 - the model-facing parameter name is `filter`
        derive: list[str] | None = None,
        group_by: list[str] | None = None,
        aggregates: list[str] | None = None,
        on: list[str] | None = None,
        join_type: str = "left",
        take: list[str] | None = None,
        columns: list[str] | None = None,
        columns_second: list[str] | None = None,
        **_: Any,
    ) -> ToolExecutionResult:
        if not context.can_use_accounting:
            raise ForbiddenError("Accounting access is required.")
        if conversation.type == ConversationType.PROJECT_GROUP:
            raise ForbiddenError("The accounting database cannot be queried in a group chat.")
        settings = get_settings()
        started = time.monotonic()

        try:
            columns_a, rows_a, _total_a = await inspector.load_inspectable_result(db, context=context, result_id=result_id)
            source_ids = [result_id]
            if mode in ("join", "diff"):
                if not second_result_id:
                    return ToolExecutionResult(text="برای join/diff باید second_result_id هم بدهی (query_id نتیجهٔ دوم).")
                columns_b, rows_b, _total_b = await inspector.load_inspectable_result(
                    db, context=context, result_id=second_result_id
                )
                source_ids.append(second_result_id)
                if mode == "join":
                    out_columns, out_rows, spec = computer.join(
                        columns_a=columns_a, rows_a=rows_a, columns_b=columns_b, rows_b=rows_b,
                        on=on or [], take=take, how=join_type,
                    )
                else:
                    out_columns, out_rows, spec = computer.diff(
                        columns_a=columns_a, rows_a=rows_a, columns_b=columns_b, rows_b=rows_b,
                        on=on or [], columns=columns, columns_second=columns_second,
                    )
            else:
                if not (filter or derive or group_by or aggregates):
                    return ToolExecutionResult(
                        text="حداقل یکی از filter، derive، group_by یا aggregates لازم است؛ برای همین نتیجه کوئری جدید ننویس."
                    )
                out_columns, out_rows, spec = computer.compute(
                    columns=columns_a, rows=rows_a,
                    filter_expr=filter, derive=derive, group_by=group_by, aggregates=aggregates,
                )
        except computer.ComputeError as exc:
            return ToolExecutionResult(text=f"{exc}\n(ستون‌ها را با inspect_accounting_result (action=profile) چک کن و دوباره تلاش کن.)")

        # Same cap as a query result: everything above it is not stored; the count stays exact.
        total_rows = len(out_rows)
        truncated = total_rows > settings.rahkaran_db_max_rows
        stored_rows = out_rows[: settings.rahkaran_db_max_rows]
        sums = _column_sums(out_columns, out_rows)
        query_id = await db_connector_service.store_derived_result(
            db, user_id=context.id, conversation_id=conversation.id, spec=spec,
            columns=out_columns, rows=stored_rows, total_rows=total_rows, truncated=truncated,
        )
        artifact = build_sql_result_artifact(
            query_id=query_id,
            question=f"compute_accounting_result: {spec}",
            sql=spec,  # the compute spec takes the SQL slot of the card, so the user sees WHAT was derived
            columns=out_columns,
            rows=stored_rows,
            truncated=truncated,
            duration_ms=int((time.monotonic() - started) * 1000),
            data_as_of={},  # freshness of the SOURCE result applies; nothing was re-executed
            max_rows=settings.rahkaran_artifact_max_rows,
            total_rows=total_rows,
            column_sums=sums,
        )
        artifact["derived_from"] = source_ids  # lineage: this card is derived from stored results, not re-run SQL
        text = computer.result_text(
            spec, out_columns, out_rows, rows_to_model=settings.rahkaran_db_rows_to_model, source_ids=source_ids
        )
        return ToolExecutionResult(text=text, artifacts=[artifact])
