from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Literal, TypedDict

import asyncio
import re
import logging

import httpx
import openai
from openai import AsyncOpenAI, BadRequestError

from app.core.config import get_settings


logger = logging.getLogger(__name__)

_STREAM_ATTEMPTS = 3
_TRANSIENT_STREAM_ERRORS = (
    httpx.RemoteProtocolError,
    httpx.ReadError,
    httpx.ReadTimeout,
    httpx.ConnectError,
    httpx.ConnectTimeout,
    openai.APIConnectionError,
    openai.APITimeoutError,
)


class ToolCall(TypedDict):
    id: str
    name: str
    arguments: str  # raw JSON string, not yet parsed - the caller decides how


# The OpenAI function-tool schema: {"type": "function", "function": {"name":
# ..., "description": ..., "parameters": <JSON Schema>}}. Left as a plain
# dict (not modeled field-by-field) since providers only ever pass it through
# to the vendor SDK verbatim.
ToolSpec = dict


class ChatMessage(TypedDict, total=False):
    role: str
    # A plain string, or a list of OpenAI content parts ({"type": "text"|"image_url", ...}) for a message with images.
    content: str | list[dict] | None
    # Set on an assistant message that called tools instead of (or before)
    # answering, so it can be replayed back into history on the next turn.
    # This is the OpenAI wire format (not the flat `ToolCall` shape `stream_chat`
    # reports in a `tool_calls` event): a list of
    # {"id": ..., "type": "function", "function": {"name": ..., "arguments": ...}}
    # - callers building this from a `ToolCall` need to re-nest it.
    tool_calls: list[dict]
    # Set on a `role: "tool"` message: which call this is the result of.
    tool_call_id: str


class ContentEvent(TypedDict):
    type: Literal["content"]
    delta: str


class ToolCallsEvent(TypedDict):
    type: Literal["tool_calls"]
    calls: list[ToolCall]


StreamEvent = ContentEvent | ToolCallsEvent


class CompletionUsage(TypedDict):
    prompt_tokens: int
    completion_tokens: int


class CompletionResult(TypedDict):
    content: str
    tool_calls: list[ToolCall]
    usage: CompletionUsage


class LLMProvider(ABC):
    """Abstract interface every chat/completion backend must implement.

    Callers never talk to the OpenAI SDK (or any vendor SDK) directly, so the
    model/vendor can be swapped, or a fallback provider added, purely via config.
    """

    @abstractmethod
    def stream_chat(
        self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None, tool_choice: str = "auto",
        reasoning_effort: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Streams the model's turn as it arrives.

        Yields zero or more `content` events (text deltas, in order), then -
        only if the model chose to call one or more tools instead of (or
        before) finishing its answer - a single trailing `tool_calls` event
        once the call(s) are fully accumulated. A turn never mixes further
        content after a `tool_calls` event; the caller runs the tools and
        starts a new `stream_chat` turn with the results appended to history.
        """

    async def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None = None,
        tool_choice: str = "auto",
        response_format: dict | None = None,
    ) -> CompletionResult:
        """One non-streaming turn. The default drains `stream_chat` (so any provider/stub works, usage unknown = 0);
        `OpenAICompatibleLLMProvider` overrides it with a real non-streaming call that reports token usage."""
        content: list[str] = []
        calls: list[ToolCall] = []
        async for event in self.stream_chat(messages, tools, tool_choice):
            if event["type"] == "content":
                content.append(event["delta"])
            else:
                calls.extend(event["calls"])
        return {"content": "".join(content), "tool_calls": calls, "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


async def _strip_tag_blocks(
    stream: AsyncIterator[str], tag_names: list[str]
) -> AsyncIterator[str]:
    """Filters out `<tag>...</tag>` blocks (for the given tag names) from a
    stream of text deltas, yielding everything else as-is.

    Some reasoning models (observed with Qwen3.x on at least one gateway)
    stream their chain-of-thought directly inside the answer's `content`
    field wrapped in tags like `<thought>`, and don't reliably honor the
    `enable_thinking` request flag that's supposed to suppress this. Since
    the tag can't be trusted to arrive as a single delta (it may be split
    across many small streamed chunks), this buffers only while a match is
    ambiguous or a stripped tag is open, and otherwise passes deltas
    straight through so real streaming is preserved outside of the (usually
    front-loaded) thinking blocks.

    Content hidden inside an open tag is held, not discarded, until the
    matching close tag actually shows up. If the stream ends first (a
    truncated response, or a tag name that doesn't behave the way this was
    written for), the held text is flushed instead of silently dropped -
    returning an unexpected block is better than returning a blank answer.
    """
    if not tag_names:
        async for delta in stream:
            yield delta
        return

    open_tags = tuple(f"<{name}>" for name in tag_names)
    longest_marker = max(len(m) for m in open_tags)

    buffer = ""
    suppressed = ""
    inside_tag_close_marker: str | None = None

    async for delta in stream:
        buffer += delta

        while True:
            if inside_tag_close_marker is not None:
                idx = buffer.find(inside_tag_close_marker)
                if idx == -1:
                    suppressed += buffer
                    buffer = ""
                    break
                suppressed = ""  # close tag confirmed: safe to discard for real
                buffer = buffer[idx + len(inside_tag_close_marker) :]
                inside_tag_close_marker = None
                continue

            earliest_idx: int | None = None
            matched_open: str | None = None
            for marker in open_tags:
                idx = buffer.find(marker)
                if idx != -1 and (earliest_idx is None or idx < earliest_idx):
                    earliest_idx = idx
                    matched_open = marker

            if earliest_idx is None:
                # No open tag found. Hold back a tail that could be the start
                # of one (e.g. buffer ends with "<thou"), emit the rest.
                safe_len = max(0, len(buffer) - (longest_marker - 1))
                if safe_len > 0:
                    yield buffer[:safe_len]
                    buffer = buffer[safe_len:]
                break

            if earliest_idx > 0:
                yield buffer[:earliest_idx]
            tag_name = matched_open[1:-1]
            inside_tag_close_marker = f"</{tag_name}>"
            buffer = buffer[earliest_idx + len(matched_open) :]

    if inside_tag_close_marker is not None and suppressed:
        yield suppressed
    if buffer:
        yield buffer


async def _meter(model: str, usage) -> None:
    """Attribute the call to the user of the current `usage_scope` (no-op outside one)."""
    from app.features.usage.service import record_usage

    details = getattr(usage, "prompt_tokens_details", None)
    await record_usage(
        model, getattr(usage, "prompt_tokens", 0) or 0, getattr(usage, "completion_tokens", 0) or 0,
        (getattr(details, "cached_tokens", 0) or 0) if details is not None else 0,
    )


def _log_usage(model: str, usage) -> None:
    """One line per call: how much of the prompt was served from the provider's prefix cache (cached_tokens)."""
    details = getattr(usage, "prompt_tokens_details", None)
    logger.info(
        "[LLM:USAGE] model=%s prompt=%s cached=%s completion=%s",
        model,
        getattr(usage, "prompt_tokens", None),
        getattr(details, "cached_tokens", None) if details is not None else None,
        getattr(usage, "completion_tokens", None),
    )


class OpenAICompatibleLLMProvider(LLMProvider):
    """Works with OpenAI itself or any OpenAI-compatible chat completions API."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        disable_thinking: bool = False,
        strip_tags: list[str] | None = None,
        reasoning_effort: str | None = None,
    ):
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        # Some gateways ignore the vendor `enable_thinking` flag and still reason for minutes (measured: a reasoning model
        # spent ~95 s thinking before the first answer token). `reasoning_effort="none"` is the standard switch that
        # really turns it off there. Opt-in per provider instance and used by streaming and non-streaming calls.
        # Non-streaming helper calls retain their compatibility retry; chat streams report unsupported values so a
        # configured or selected effort is never silently ignored.
        self._reasoning_effort = reasoning_effort or None
        self._model = model
        # `enable_thinking` is a vendor extension (not a standard OpenAI
        # param), only sent via extra_body when this flag is on - real
        # OpenAI models never see it.
        self._disable_thinking = disable_thinking
        self._strip_tags = strip_tags or []

    async def _raw_content_stream(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None,
        tool_calls_out: list[ToolCall],
        tool_choice: str = "auto",
        reasoning_effort: str | None = None,
    ) -> AsyncIterator[str]:
        """Yields content deltas only (for `_strip_tag_blocks` to filter).

        Tool-call fragments are accumulated as a side effect instead of
        yielded, since the OpenAI streaming API splits one logical call's
        `id`/`function.name`/`function.arguments` across many chunks, keyed
        by an `index` that identifies which (possibly parallel) call a
        fragment belongs to. Once a chunk's `finish_reason` confirms the
        model is done (`"tool_calls"`), the fully-assembled calls are
        appended to `tool_calls_out` for the caller to pick up after this
        generator is exhausted.
        """
        extra_body = {"enable_thinking": False} if self._disable_thinking else None
        kwargs: dict = {}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        effort = reasoning_effort if reasoning_effort is not None else self._reasoning_effort
        if effort:
            kwargs["reasoning_effort"] = effort
        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,  # type: ignore[arg-type]
            stream=True,
            stream_options={"include_usage": True},
            extra_body=extra_body,
            **kwargs,
        )

        accumulated: dict[int, dict[str, str]] = {}
        async for chunk in stream:
            if getattr(chunk, "usage", None) is not None:
                _log_usage(self._model, chunk.usage)
                await _meter(self._model, chunk.usage)
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            delta = choice.delta

            if delta.content:
                yield delta.content

            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    entry = accumulated.setdefault(
                        tc_delta.index, {"id": "", "name": "", "arguments": ""}
                    )
                    if tc_delta.id:
                        entry["id"] = tc_delta.id
                    if tc_delta.function is not None:
                        if tc_delta.function.name:
                            entry["name"] += tc_delta.function.name
                        if tc_delta.function.arguments:
                            entry["arguments"] += tc_delta.function.arguments

            if choice.finish_reason == "tool_calls":
                for _, entry in sorted(accumulated.items()):
                    tool_calls_out.append(
                        {"id": entry["id"], "name": entry["name"], "arguments": entry["arguments"]}
                    )

    async def _stream_events(
        self, messages: list[ChatMessage], tools: list[ToolSpec] | None, tool_choice: str = "auto",
        reasoning_effort: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        # Gateways sometimes drop a connection ("incomplete chunked read"). If that happens before a single token was delivered
        # to the caller, nothing is lost by asking again; once content has been yielded it cannot be replayed, so the error is raised.
        for attempt in range(1, _STREAM_ATTEMPTS + 1):
            tool_calls: list[ToolCall] = []
            delivered = False
            try:
                content_stream = self._raw_content_stream(messages, tools, tool_calls, tool_choice, reasoning_effort)
                async for stripped in _strip_tag_blocks(content_stream, self._strip_tags):
                    delivered = True
                    yield {"type": "content", "delta": stripped}
                # `content_stream` is now fully drained, so `tool_calls` (populated
                # as a side effect while draining it) is final.
                if tool_calls:
                    yield {"type": "tool_calls", "calls": tool_calls}
                return
            except _TRANSIENT_STREAM_ERRORS as exc:
                if delivered or attempt == _STREAM_ATTEMPTS:
                    raise
                logger.warning("LLM stream interrupted before any output (attempt %d/%d): %s", attempt, _STREAM_ATTEMPTS, exc)
                await asyncio.sleep(1.5 * attempt)

    def stream_chat(
        self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None, tool_choice: str = "auto",
        reasoning_effort: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        return self._stream_events(messages, tools, tool_choice, reasoning_effort)

    async def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None = None,
        tool_choice: str = "auto",
        response_format: dict | None = None,
        temperature: float = 0,
    ) -> CompletionResult:
        extra_body = {"enable_thinking": False} if self._disable_thinking else None
        kwargs: dict = {}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        if response_format:
            kwargs["response_format"] = response_format
        if self._reasoning_effort:
            kwargs["reasoning_effort"] = self._reasoning_effort
        for attempt in range(1, _STREAM_ATTEMPTS + 1):
            try:
                try:
                    response = await self._client.chat.completions.create(
                        model=self._model, messages=messages, temperature=temperature, extra_body=extra_body, **kwargs  # type: ignore[arg-type]
                    )
                except BadRequestError:
                    if "reasoning_effort" not in kwargs:
                        raise
                    logger.warning("LLM gateway rejected reasoning_effort; retrying without it")
                    kwargs.pop("reasoning_effort")
                    self._reasoning_effort = None  # don't pay the failed round-trip again on this instance
                    response = await self._client.chat.completions.create(
                        model=self._model, messages=messages, temperature=temperature, extra_body=extra_body, **kwargs  # type: ignore[arg-type]
                    )
                break
            except _TRANSIENT_STREAM_ERRORS as exc:
                if attempt == _STREAM_ATTEMPTS:
                    raise
                logger.warning("LLM completion failed (attempt %d/%d): %s", attempt, _STREAM_ATTEMPTS, exc)
                await asyncio.sleep(1.5 * attempt)
        if response.usage is not None:
            _log_usage(self._model, response.usage)
            await _meter(self._model, response.usage)
        message = response.choices[0].message
        text = message.content or ""
        for tag in self._strip_tags:
            text = re.sub(rf"<{tag}>.*?</{tag}>", "", text, flags=re.DOTALL)
        return {
            "content": text,
            "tool_calls": [
                {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments or "{}"}
                for tc in (message.tool_calls or [])
            ],
            "usage": {
                "prompt_tokens": getattr(response.usage, "prompt_tokens", 0) or 0,
                "completion_tokens": getattr(response.usage, "completion_tokens", 0) or 0,
            },
        }


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=settings.llm_api_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        disable_thinking=settings.llm_disable_thinking,
        strip_tags=settings.llm_strip_content_tags,
        reasoning_effort=settings.llm_reasoning_effort or None,
    )


def get_rerank_llm_provider() -> LLMProvider:
    """Provider for re-ranking search results: `llm_rerank_model` when set, otherwise the default chat model."""
    settings = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=settings.llm_api_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_rerank_model or settings.llm_model,
        disable_thinking=settings.llm_disable_thinking,
        strip_tags=settings.llm_strip_content_tags,
    )


def get_sql_llm_provider() -> LLMProvider:
    """Provider for writing SQL: `llm_sql_model` when set, otherwise the default chat model."""
    settings = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=settings.llm_api_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_sql_model or settings.llm_model,
        disable_thinking=settings.llm_disable_thinking,
        strip_tags=settings.llm_strip_content_tags,
    )


def get_vr_llm_provider() -> LLMProvider:
    """Provider for the volume-report agent: `llm_vr_model` when set, otherwise the default chat model (no cache)."""
    settings = get_settings()
    return OpenAICompatibleLLMProvider(
        base_url=settings.llm_api_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_vr_model or settings.llm_model,
        disable_thinking=settings.llm_disable_thinking,
        strip_tags=settings.llm_strip_content_tags,
    )
