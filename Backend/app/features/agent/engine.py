import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.capabilities import VOLUME_REPORTS
from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.features.agent.schemas import AgentTurnResult, SourceCitation, ToolExecutionResult
from app.features.agent.scope import resolve_retrieval_scope
from app.features.agent.tool_trace import ToolLineFilter, files_line, tools_line
from app.features.agent.tools.folder_tools import project_tree_summary
from app.features.agent.tools.registry import ToolRegistry, build_default_registry
from app.features.auth.models import User
from app.features.chat.financial import FINANCIAL_PLACEHOLDER
from app.features.chat.models import Conversation, ConversationType, Message, SenderType
from app.features.documents import service as documents_service
from app.features.agent.citations import SourcesTagFilter, select_citations, sources_line
from app.features.usage.service import quota_exhausted, usage_scope
from app.providers.llm_provider import ChatMessage, get_llm_provider

logger = logging.getLogger(__name__)
settings = get_settings()

# Hard cap on tool-call round-trips per turn: on the final step the model may not call tools (`tool_choice="none"`), so
# it must answer with whatever it has learned so far rather than looping forever.
# browse folders -> search -> (reworded search | read the exact pages) -> answer needs room; the last step caps the cost.
# Accounting turns are the deepest: ask_accounting_db -> inspect_accounting_result -> compute_accounting_result -> answer
# already spends 3 steps, so an exploration query + refinement no longer fits in 8 (raised to 10, phase 4).
MAX_STEPS = 10
_QUOTA_TEXT = "سقف مصرف توکن شما به پایان رسید و پاسخ کامل نشد. برای ادامه با مدیر سیستم تماس بگیرید."

# Shown to the user when the model still has no answer after the tool budget and the answer-only retry.
_NO_ANSWER_TEXT = (
    "نتوانستم در محدودیت تعداد مراحل جستجو به پاسخ قطعی برسم. لطفاً پرسش را دقیق‌تر یا کوچک‌تر مطرح کنید "
    "(مثلاً نام سند یا شماره صفحه را بنویسید)."
)

_FORCE_ANSWER_NOTE = (
    "[System message, not from the user: the tool-call budget for this turn is used up and no more tools are available. "
    "Write the final answer NOW, in the user's language, from what the tools already returned. State what you found, "
    "cite the document and page, and say plainly what you could not confirm. Do not call any tool.]"
)


def _budget_note(step: int) -> str:
    """One line appended to every tool result so the model knows where it is in the turn's step budget."""
    left = MAX_STEPS - step - 2  # the last step is answer-only, so it is not a tool step
    if left <= 0:
        return f"\n\n[Step {step + 1}/{MAX_STEPS}: no tool steps remain - your next message must be the final answer.]"
    return (
        f"\n\n[Step {step + 1}/{MAX_STEPS}: {left} tool step(s) remain, then one answer-only step. "
        "Stop searching once you have enough to answer.]"
    )

# Caps the attachment metadata injected into the prompt each turn.
_MAX_LISTED_ATTACHMENTS = 50

SYSTEM_PROMPT = (
    "You are the internal AI assistant for this organization. Answer clearly and "
    "concisely. You have tools to search the knowledge base, read documents, list "
    "projects and attachments, and recall or save project memory - use them "
    "whenever they would give a better-grounded answer than your own knowledge, "
    "rather than guessing or asking the user to look something up themselves. "
    "You can only see two kinds of files: this chat's own uploads and the "
    "project's knowledge base. Never claim to have read a file you did not open "
    "with a tool, and never describe a file that a tool did not return.\n\n"
    "Document and image processing: ALL documents and images uploaded to this system (PDFs, Word documents, "
    "scanned letters, and images like PNG/JPEG) are automatically pre-processed by a multi-stage layout OCR pipeline. "
    "Their full extracted text is already clean, indexed, and directly accessible via your document tools.\n\n"
    "How to read and answer questions about documents and images:\n"
    "1. When the user mentions a document by name or asks for the full text, content, transcription, or summary of a document or image "
    "(e.g., '@doc.pdf', 'متن این تصویر را بده', 'کل نامه را بنویس', 'فایل را بخوان'): Find its document_id from the chat uploaded files list or "
    "the project tree (or call browse_folder if it is in a folder), then immediately call 'read_entire_document' or 'read_document_pages'. "
    "You can also pass its filename or document_id to get_document_info to inspect its page count and facts. "
    "Never conclude a mentioned document is missing just because the chat uploaded files list is empty - always check the project tree or browse_folder!\n"
    "2. For specific topical or factual questions across documents (e.g., specific terms, numbers, clauses, dates): "
    "Use 'search_knowledge_base' with a targeted Persian query describing the fact/topic. Its results already include the "
    "full text of matching pages.\n"
    "3. Visual inspection ('view_document_page'): Use ONLY for non-text visual graphics such as architectural/engineering "
    "drawings (beams, dimensions drawn on blueprints), floor plans, maps, or graphical diagrams where visual layout inspection "
    "is strictly necessary. NEVER use view_document_page to read or transcribe textual letters, documents, or forms.\n"
    "4. Spreadsheets (xlsx / xls / csv): for any exact value, lookup of a person or row, filter, count, sum, average or ranking, call "
    "'describe_spreadsheet' once (to learn the real column names) and then 'query_spreadsheet' with SQL - do NOT read numbers out of "
    "search or page text, which loses the column alignment. Never add up or compare numbers yourself - not even numbers already shown "
    "earlier in the chat: run a new query (SUM/COUNT in SQL) and state which sheet you used. Quote the values exactly as returned, and cite the sheet and the "
    "`_row` (and file column letter when given) from the result - never invent a sheet, row or column. If the name the user typed "
    "matches no row, say so plainly and offer the similar names the tool lists; never answer for a different person without asking.\n\n"
    "Sources: end every answer that uses documents with one block, after the answer text and nothing after it: "
    "<sources>file name|page; file name|page</sources> - only the documents and pages (as shown in the tool results) that your "
    "answer is really based on, at most 6, exactly as the tool results name them. For a spreadsheet give just the file name. "
    "Omit the block when the answer used no document. Do not repeat the sources in the answer text itself.\n\n"
    "Earlier answers may end with a '[ابزارهای این پاسخ: ...]' note added by the system: the tool calls that answer used. "
    "Their results are not kept. For a follow-up, run the same call again or refine it instead of searching from scratch; "
    "never take figures from the note, and never write such a note yourself.\n\n"
    "Excel files: when the user asks for an Excel / spreadsheet file, make it with create_excel_file instead of printing a "
    "table. An accounting result table already has its own Excel download button, so do not rebuild one unless the user "
    "wants it reshaped or combined with other data. A '[فایل‌های اکسل این پاسخ: ...]' history note lists files made "
    "earlier; never write it yourself.\n\n"
    f"Step budget: a turn allows at most {MAX_STEPS} model steps; the last one cannot call tools, and every tool result ends with a "
    "'[Step n/N ...]' line telling you where you are. Plan for it: do not repeat a search with near-identical wording, prefer "
    "reading the exact pages a search pointed to, and when few steps remain answer with what you have, saying what is unconfirmed."
)

_PROJECT_TREE_INTRO = (
    "\n\nProject knowledge base - top level (folders show their total file counts):\n"
    "Explore it like a file manager: when the question names a folder, a topic area, a document type or a file, call "
    "browse_folder on the matching folder (then its subfolders) to find the file and open it with read_document_pages / "
    "read_entire_document. search_knowledge_base also matches file and folder names and accepts path_prefix to search "
    "inside one folder. Do NOT conclude that something is missing from the knowledge base before you have browsed the "
    "relevant folder; a file whose status is not 'ready' (processing / failed / unsupported / cancelled) exists but cannot "
    "be read yet - tell the user that instead of saying it does not exist.\n"
)

# Tools whose `agent_activity` status should read "reading_documents" rather
# than the default "searching", purely for a more accurate client-side label.
_DOCUMENT_READ_TOOLS = {
    "get_document_info",
    "read_document_pages",
    "view_document_page",
    "read_entire_document",
    "get_current_chat_attachments",
    "browse_folder",
    "describe_spreadsheet",
    "query_spreadsheet",
}

_SQL_RESULT_TYPE = "sql_result"
_ROLE_MARKER_TYPE = "sql_result_role"

# {{rN.row_count}} / {{rN.sum.ستون}} — the model must never TYPE totals; it references a result and the engine
# substitutes the exact stored value (stream-safe: a token split across chunks is held back until complete).
_PLACEHOLDER_TOKEN = re.compile(r"\{\{\s*(r\d+)\.(row_count|sum\.[^{}]+)\s*\}\}")
_PLACEHOLDER_MAX_HOLD = 120


class PlaceholderFilter:
    """Stream filter that resolves result placeholders to exact numbers from this turn's sql_result artifacts.
    Unknown result ids or column names pass through literally (the model sees what it wrote and can correct)."""

    def __init__(self, aliases: dict[str, dict]):
        self._aliases = aliases
        self._buf = ""

    def _replace(self, match: re.Match) -> str:
        artifact = self._aliases.get(match.group(1))
        if not artifact:
            return match.group(0)
        field = match.group(2)
        if field == "row_count":
            value = artifact.get("row_count")
            return f"{value:,}" if isinstance(value, (int, float)) else match.group(0)
        if field.startswith("sum."):
            column = field[4:]
            value = (artifact.get("column_sums") or {}).get(column)
            if not isinstance(value, (int, float)):
                return match.group(0)
            return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"
        return match.group(0)

    def feed(self, text: str) -> str:
        self._buf += text
        out = _PLACEHOLDER_TOKEN.sub(self._replace, self._buf)
        hold = out.rfind("{{")
        if hold != -1 and len(out) - hold <= _PLACEHOLDER_MAX_HOLD and "}}" not in out[hold:]:
            self._buf = out[hold:]
            return out[:hold]
        self._buf = ""
        return out

    def finish(self) -> str:
        out = _PLACEHOLDER_TOKEN.sub(self._replace, self._buf)
        self._buf = ""
        return out


# Numbers of at least four digits in the answer should come from tool output; anything else is flagged
# (not blocked) so ops can see fabricated figures. Unit conversions (تومان/میلیون/میلیارد) and year-like
# numbers are exempt - the model is told to convert units.
_PLACEHOLDER_SCALES = (1, 10, 100, 1_000, 10_000, 1_000_000, 1_000_000_000, 10_000_000_000, 1_000_000_000_000)


def _scan_unverified_numbers(text: str, artifacts: list[dict]) -> list[str]:
    import json as _json

    if not text or not artifacts:
        return []
    corpus = _json.dumps(artifacts, ensure_ascii=False, default=str)
    corpus_digits = re.sub(r"[^0-9]", "", corpus)
    suspects: list[str] = []
    for match in re.finditer(r"[0-9۰-۹][0-9۰-۹,،.]*", text):
        raw = match.group(0).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        digits = re.sub(r"[^0-9]", "", raw)
        if len(digits) < 4 or (1300 <= int(digits) % 10000 <= 1499):  # years and date fragments are always fine
            continue
        value = int(digits)
        if not any(str(value * scale) in corpus_digits for scale in _PLACEHOLDER_SCALES):
            suspects.append(match.group(0))
    return suspects


def _apply_result_marker(all_artifacts: list[dict], marker: dict) -> dict | None:
    """present_accounting_result: flip the matching sql_result artifact to role="final" (demoting any previous
    final) and attach the optional title/note. Returns the updated artifact for re-streaming, None if the
    result_id does not match anything this turn."""
    rid = marker.get("result_id")
    target = next(
        (a for a in all_artifacts if isinstance(a, dict) and a.get("type") == _SQL_RESULT_TYPE and a.get("query_id") == rid),
        None,
    )
    if target is None:
        return None
    for other in all_artifacts:
        if other is not target and isinstance(other, dict) and other.get("type") == _SQL_RESULT_TYPE:
            other["role"] = "source"
    target["role"] = "final"
    if marker.get("title"):
        target["title"] = str(marker["title"])[:120]
    if marker.get("note"):
        target["note"] = str(marker["note"])[:200]
    return target


def finalize_sql_roles(all_artifacts: list[dict]) -> None:
    """The normal path (present_accounting_result costs a whole model call, so the model only uses it for an
    exception): unless it marked one, the last non-empty sql_result is the
    answer table, everything else is a source. Pure role assignment - never changes the data."""
    sql_results = [a for a in all_artifacts if isinstance(a, dict) and a.get("type") == _SQL_RESULT_TYPE and a.get("role")]
    if not sql_results or any(a["role"] == "final" for a in sql_results):
        return
    final = next((a for a in reversed(sql_results) if a.get("row_count") or a.get("rows_fetched")), sql_results[-1])
    for a in sql_results:
        a["role"] = "final" if a is final else "source"

AgentCallback = Callable[[str, dict], Awaitable[None]]


class AgentEngine:
    """Runs one assistant turn: builds the prompt from conversation history,
    lets the model call tools (via native tool-calling, up to `MAX_STEPS`
    round-trips), and streams the final answer out through `callback`.

    `callback(event, data)` is transport-agnostic - the caller wires it to
    SSE frames for personal chat or a websocket broadcast for group chat
    (see `chat/service.py`). Events: `agent_activity` (status updates while
    a tool runs or the final answer starts generating) and `delta` (a
    content token of the final answer).
    """

    def __init__(self, registry: ToolRegistry | None = None):
        self._registry = registry or build_default_registry()

    async def run_agent_loop(
        self,
        db: AsyncSession,
        conversation: Conversation,
        context: UserContext,
        callback: AgentCallback,
        reasoning_effort: str | None = None,
    ) -> AgentTurnResult:
        """Runs the turn with every model call attributed to the asking user (token quota, see features/usage)."""
        with usage_scope(context.id, "chat", conversation.id):
            return await self._run_agent_loop(db, conversation, context, callback, reasoning_effort)

    async def _run_agent_loop(
        self,
        db: AsyncSession,
        conversation: Conversation,
        context: UserContext,
        callback: AgentCallback,
        reasoning_effort: str | None = None,
    ) -> AgentTurnResult:
        """Assumes the current turn's user message has already been
        persisted to the `messages` table by the caller, so it's picked up
        here as the last row of history rather than passed separately."""
        messages = await self._build_messages(db, conversation, context)
        tools = self._registry.to_openai_tools(context, conversation)
        llm_provider = get_llm_provider()

        turn_start = time.monotonic()
        user_msg = messages[-1].get("content", "") if messages else ""
        user_preview = " ".join(str(user_msg)[:120].split())
        logger.info("=" * 70)
        logger.info(
            "[AGENT:TURN_START] Conv: %s | User: %s",
            conversation.id,
            getattr(context, "email", "user"),
        )
        logger.info("[AGENT:USER_QUERY] %s", repr(user_preview))

        all_citations: list[SourceCitation] = []
        all_artifacts: list[dict] = []
        # {{rN...}} placeholders resolve against this turn's sql_result artifacts, aliased r1, r2, ... in arrival order.
        sql_aliases: dict[str, dict] = {}
        placeholder_filter = PlaceholderFilter(sql_aliases)
        # Identical tool calls (same name + arguments) within one turn run once: the model sometimes issues the same call twice
        # (in parallel or in consecutive steps); repeating a database question costs two LLM calls and two queries for nothing.
        executed_calls: dict[tuple[str, str], ToolExecutionResult] = {}
        full_response = ""
        sources_block = ""
        page_images_sent = 0

        for step in range(MAX_STEPS):
            if step > 0 and await quota_exhausted(context.id):
                # The quota ran out during this turn (soft limit: checked between steps). A fixed message instead of one more
                # model call to word an answer.
                logger.warning("[AGENT:QUOTA] Token quota exhausted mid-turn for user %s", context.id)
                full_response = _QUOTA_TEXT
                await callback("delta", {"content": full_response})
                break
            is_last_step = step == MAX_STEPS - 1
            # The last step keeps the same tool list but forbids calling one: dropping `tools` would change the start of
            # the request and throw away the provider's prefix cache for the whole prompt.
            extra = {"tool_choice": "none"} if is_last_step and tools else {}
            step_tools = tools or None

            content_buffer = ""
            tool_calls: list = []
            generating_emitted = False
            tag_filter = SourcesTagFilter()
            echo_filter = ToolLineFilter()
            step_streamed: list[str] = []  # placeholder-filtered pieces of THIS step's answer text

            stream_options = {**extra, **({"reasoning_effort": reasoning_effort} if reasoning_effort else {})}
            async for event in llm_provider.stream_chat(messages, tools=step_tools, **stream_options):
                if event["type"] == "content":
                    if not generating_emitted:
                        await callback("agent_activity", {"status": "generating"})
                        generating_emitted = True
                    content_buffer += event["delta"]
                    if shown := echo_filter.feed(tag_filter.feed(event["delta"])):
                        shown = placeholder_filter.feed(shown)
                        if shown:
                            step_streamed.append(shown)
                            await callback("delta", {"content": shown})
                else:
                    tool_calls = event["calls"]
            if tail := echo_filter.feed(tag_filter.finish()) + echo_filter.finish():
                tail = placeholder_filter.feed(tail)
                if tail:
                    step_streamed.append(tail)
                    await callback("delta", {"content": tail})

            if not tool_calls:
                full_response = ("".join(step_streamed) + placeholder_filter.finish()).rstrip()
                sources_block = tag_filter.block
                break

            if is_last_step:
                # `tool_choice="none"` is ignored by some gateways. Do not run these calls (the loop is over and nothing
                # would read their results): ask once more, without tools, for the answer.
                logger.warning("[AGENT:FORCED_ANSWER] Model called tools on the answer-only step; retrying without tools")
                if tag_filter.visible.strip():
                    full_response = ("".join(step_streamed) + placeholder_filter.finish()).rstrip()
                    sources_block = tag_filter.block
                else:
                    full_response, sources_block = await self._force_final_answer(llm_provider, messages, callback, placeholder_filter, reasoning_effort)
                break

            messages.append(
                {
                    "role": "assistant",
                    "content": content_buffer or None,
                    "tool_calls": [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {"name": call["name"], "arguments": call["arguments"]},
                        }
                        for call in tool_calls
                    ],
                }
            )

            step_images: list[str] = []
            for call in tool_calls:
                call_key = (call["name"], _canonical_args(call["arguments"]))
                if call_key in executed_calls:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "content": executed_calls[call_key].text + _budget_note(step),
                        }
                    )
                    continue
                if call["name"] in _DOCUMENT_READ_TOOLS:
                    status = "reading_documents"
                elif call["name"] in ("ask_accounting_db", "present_accounting_result", "compute_accounting_result"):
                    status = "querying_database"
                else:
                    status = "searching"
                await callback(
                    "agent_activity",
                    {"status": status, "tool": call["name"], "args": _safe_parse_args(call["arguments"])},
                )

                logger.info(
                    "[AGENT:TOOL_CALL] Step %d/%d -> Function '%s' | Args: %s",
                    step + 1,
                    MAX_STEPS,
                    call["name"],
                    call["arguments"],
                )
                tool_t0 = time.monotonic()
                result = await self._registry.dispatch(
                    call["name"], call["arguments"], db=db, context=context, conversation=conversation
                )
                tool_dur = time.monotonic() - tool_t0
                preview_text = " ".join(result.text[:90].split()) if result.text else ""
                logger.info(
                    "[AGENT:TOOL_RESULT] '%s' in %.2fs -> %d chars, %d citations, %d images | Preview: %s",
                    call["name"],
                    tool_dur,
                    len(result.text),
                    len(result.citations),
                    len(result.images),
                    repr(preview_text),
                )

                executed_calls[call_key] = result
                all_citations.extend(result.citations)
                # present_accounting_result markers never reach the client: they flip the matching sql_result's
                # role and the updated artifact is re-streamed so the live UI can move the highlight.
                marker_updates: list[dict] = []
                for artifact in list(result.artifacts):
                    if isinstance(artifact, dict) and artifact.get("type") == _ROLE_MARKER_TYPE:
                        result.artifacts.remove(artifact)
                        updated = _apply_result_marker(all_artifacts, artifact)
                        if updated:
                            marker_updates.append(updated)
                all_artifacts.extend(result.artifacts)
                for artifact in all_artifacts:  # stable aliases for {{rN...}} placeholders
                    if isinstance(artifact, dict) and artifact.get("type") == _SQL_RESULT_TYPE and not artifact.get("alias"):
                        artifact["alias"] = f"r{len(sql_aliases) + 1}"
                        sql_aliases[artifact["alias"]] = artifact
                # Delivered immediately (not only with the final message) so the client can show e.g. the database result
                # even if the model's closing summary fails to stream.
                for artifact in marker_updates:
                    await callback("artifact", {"artifact": artifact})
                for artifact in result.artifacts:
                    await callback("artifact", {"artifact": artifact})
                tool_text = result.text
                if result.images:
                    room = max(0, settings.agent_max_page_views_per_turn - page_images_sent)
                    kept = result.images[:room]
                    page_images_sent += len(kept)
                    step_images.extend(kept)
                    if len(kept) < len(result.images):
                        tool_text += (
                            f"\n(Page-image limit reached for this turn ({settings.agent_max_page_views_per_turn}): "
                            "this page was NOT attached. Answer from what you have and say so.)"
                        )
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": tool_text + _budget_note(step)})

            if step_images:
                # Tool messages are text-only, and they must directly follow the assistant's tool calls: the page images go
                # in one user message after all of them. They are not saved to the conversation, only used for this turn.
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "[System message, not from the user: the page image(s) you asked to see are attached "
                                    "below, in the order you requested them. Look at them yourself to answer the user's "
                                    "last question; quote numbers exactly as drawn and say where on the page you read them.]"
                                ),
                            },
                            *({"type": "image_url", "image_url": {"url": url, "detail": "high"}} for url in step_images),
                        ],
                    }
                )

        if not full_response.strip():
            logger.warning("[AGENT:NO_ANSWER] Turn ended without an answer; sending the fallback text")
            full_response = _NO_ANSWER_TEXT
            await callback("delta", {"content": full_response})

        finalize_sql_roles(all_artifacts)
        unverified_numbers = _scan_unverified_numbers(full_response, all_artifacts)
        if unverified_numbers:
            logger.warning(
                "[AGENT:NUMBER_GUARD] Answer contains numbers not found in tool output: %s",
                unverified_numbers,
            )
        citations = select_citations(all_citations, sources_block) if all_citations else []
        turn_dur = time.monotonic() - turn_start
        logger.info(
            "[AGENT:TURN_COMPLETE] Turn finished in %.2fs | Response: %d chars | Citations: %d | Artifacts: %d",
            turn_dur,
            len(full_response),
            len(citations),
            len(all_artifacts),
        )
        logger.info("=" * 70)

        return AgentTurnResult(
            content=full_response,
            citations=citations,
            artifacts=all_artifacts,
            unverified_numbers=unverified_numbers,
        )

    @staticmethod
    async def _force_final_answer(
        llm_provider, messages: list[ChatMessage], callback: AgentCallback, placeholder_filter: "PlaceholderFilter",
        reasoning_effort: str | None = None,
    ) -> tuple[str, str]:
        """One tool-less call asking for the final answer: `(visible text, sources block)`, empty if none is given."""
        messages.append({"role": "user", "content": _FORCE_ANSWER_NOTE})
        tag_filter = SourcesTagFilter()
        echo_filter = ToolLineFilter()
        pieces: list[str] = []
        stream_options = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}
        async for event in llm_provider.stream_chat(messages, tools=None, **stream_options):
            if event["type"] == "content":
                if shown := echo_filter.feed(tag_filter.feed(event["delta"])):
                    shown = placeholder_filter.feed(shown)
                    if shown:
                        pieces.append(shown)
                        await callback("delta", {"content": shown})
        if tail := echo_filter.feed(tag_filter.finish()) + echo_filter.finish():
            tail = placeholder_filter.feed(tail)
            if tail:
                pieces.append(tail)
                await callback("delta", {"content": tail})
        return ("".join(pieces) + placeholder_filter.finish()).rstrip(), tag_filter.block

    async def _build_messages(
        self, db: AsyncSession, conversation: Conversation, context: UserContext | None = None
    ) -> list[ChatMessage]:
        history = await _load_history(db, conversation.id)

        # Order matters for the provider's prefix cache: everything that is identical from turn to turn comes first, then
        # what changes rarely (the project tree), then what changes often (this chat's uploads).
        system_content = SYSTEM_PROMPT
        group = conversation.type == ConversationType.PROJECT_GROUP
        if group:
            system_content += (
                f"\n\nYou are participating in a team group chat with multiple human "
                f"participants. You only get invoked when a message starts with "
                f"'{settings.ai_trigger_token}'. Each human message below is prefixed "
                f"with the sender's name so you can tell participants apart."
            )

        can_query_accounting = (
            settings.rahkaran_db_enabled
            and context is not None
            and context.can_use_accounting
            and not group
        )
        if can_query_accounting:
            system_content += (
                "\n\nYou have access to the company's official accounting database via the "
                "'ask_accounting_db' tool. When asked about financial reports, accounts, vouchers, contract costs, "
                "customer/vendor balances, payroll, employee counts, or company assets, query the database "
                "with ask_accounting_db. Call it ONCE per question (a self-contained Persian question that includes any "
                "name, period or contract mentioned earlier in the chat). When filling a form or questionnaire from a document, "
                "read its definitions and footnotes first and put every inclusion/exclusion rule and the meaning of the year "
                "into the question; for items the database does not hold, say where the user can get them. The user's screen shows the exact SQL and the full result "
                "table under your reply, so keep your answer short, quote figures exactly as they appear in the returned table, "
                "state the unit (Rial / Toman) and mention if the data are provisional; never invent numbers. "
                "Never state how many rows the table has yourself: quote only the 'total rows' figure from the tool result. "
                "If the tool result says zero rows or that no query could be built, say that the query returned nothing / could not be built "
                "(and which filters were applied) - never claim that the data does not exist, and never invent a reason."
            )

        if settings.volume_report_enabled and context is not None and context.has_capability(VOLUME_REPORTS):
            # After the accounting clause and before the project tree: keeps the stable prefix cache-friendly.
            system_content += (
                "\n\nFor questions about weekly/monthly physical work volumes (excavation, fill, subbase, base, asphalt, concrete, rebar, "
                "formwork, prime/tack coat, precast, pile drilling, pipe laying, mining load) use 'get_volume_report'. Quote its figures exactly; "
                "if no report is published, say so and offer to prepare one; never guess these figures from raw spreadsheets with query_spreadsheet."
            )

        project_id = resolve_retrieval_scope(context, conversation) if context is not None else None
        if project_id is not None:
            tree = await project_tree_summary(db, project_id)
            system_content += _PROJECT_TREE_INTRO + (tree or "(the project has no files yet)")

        # Metadata only - never file content. The model decides which of
        # these to open, and in what order, using the document tools.
        attachments = await documents_service.list_conversation_documents(db, conversation.id)
        if attachments:
            listing = "\n".join(
                f"- {doc.filename} (document_id: {doc.id}, status: {doc.status.value})"
                for doc in attachments[:_MAX_LISTED_ATTACHMENTS]
            )
            system_content += (
                "\n\nFiles uploaded directly to this chat (all text and OCR processing is completed; "
                "to read the full text/transcription of an uploaded file or image, call read_entire_document with its document_id):\n"
                + listing
            )

        sender_names: dict[uuid.UUID, str] = {}
        if group:
            sender_ids = {msg.sender_id for msg in history if msg.sender_id is not None}
            if sender_ids:
                result = await db.execute(select(User).where(User.id.in_(sender_ids)))
                sender_names = {user.id: (user.full_name or user.email) for user in result.scalars().all()}

        # Figures from the accounting database must not reach a model that is answering someone without that access
        # (access revoked since, or an admin reading another user's chat): the model would repeat them.
        hide_financial = context is None or not context.can_use_accounting
        messages: list[ChatMessage] = [{"role": "system", "content": system_content}]
        for msg in history:
            role = "assistant" if msg.sender_type == SenderType.ASSISTANT else "user"
            content = FINANCIAL_PLACEHOLDER if (hide_financial and msg.contains_financial) else msg.content
            if role == "assistant" and msg.sources and content is msg.content:
                if line := sources_line(msg.sources):
                    content = f"{content}\n\n{line}"
            if role == "assistant" and content is not FINANCIAL_PLACEHOLDER:
                if line := tools_line(msg.steps):
                    content = f"{content}\n\n{line}"
                if line := files_line(msg.artifacts):
                    content = f"{content}\n\n{line}"
            if role == "user" and msg.attachments:
                line = _attachments_line(msg.attachments)
                content = f"{content}\n\n{line}" if content else line
            if group and role == "user" and msg.sender_id is not None:
                content = f"{sender_names.get(msg.sender_id, 'User')}: {content}"
            messages.append({"role": role, "content": content})
        return messages


def _attachments_line(attachments: list) -> str:
    """Which files came with a message, so «this file» / «the previous file» resolve. Names and ids only (no status:
    the line must stay identical from turn to turn for the provider's prefix cache)."""
    listed = "، ".join(f"{doc.filename} (document_id: {doc.id})" for doc in attachments[:_MAX_LISTED_ATTACHMENTS])
    hidden = len(attachments) - _MAX_LISTED_ATTACHMENTS
    return f"[فایل‌های پیوست این پیام: {listed}{f' و {hidden} فایل دیگر' if hidden > 0 else ''}]"


async def _load_history(db: AsyncSession, conversation_id: uuid.UUID, limit: int = 30) -> list[Message]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.status != "generating")
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    return list(reversed(result.scalars().all()))


def _canonical_args(arguments_json: str) -> str:
    try:
        return json.dumps(json.loads(arguments_json) if arguments_json else {}, sort_keys=True, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        return arguments_json or ""


def _safe_parse_args(arguments_json: str) -> dict:
    try:
        return json.loads(arguments_json) if arguments_json else {}
    except (json.JSONDecodeError, TypeError):
        return {}
