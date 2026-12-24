"""`reasoning_effort` is opt-in per provider instance: sent when asked for, never required, and a gateway that rejects it
is retried once without it (so enabling it can't break a call)."""

import httpx
import openai
import pytest

from app.providers.llm_provider import OpenAICompatibleLLMProvider


class _Msg:
    content = '{"ok": true}'
    tool_calls = None


class _Resp:
    choices = [type("C", (), {"message": _Msg()})()]
    usage = None


class _FakeClient:
    def __init__(self, reject_effort: bool = False):
        self.calls: list[dict] = []
        self.reject_effort = reject_effort
        self.chat = type("Chat", (), {"completions": self})()

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.reject_effort and "reasoning_effort" in kwargs:
            request = httpx.Request("POST", "https://gw.example/v1/chat/completions")
            raise openai.BadRequestError("unknown parameter reasoning_effort", response=httpx.Response(400, request=request), body=None)
        return _Resp()


def _provider(client, **kwargs):
    provider = OpenAICompatibleLLMProvider(base_url="https://gw.example/v1", api_key="k", model="m", **kwargs)
    provider._client = client
    return provider


async def test_default_provider_does_not_send_reasoning_effort():
    client = _FakeClient()
    await _provider(client).complete([{"role": "user", "content": "x"}])
    assert "reasoning_effort" not in client.calls[0]


async def test_opt_in_sends_it_alongside_the_vendor_flag():
    client = _FakeClient()
    result = await _provider(client, disable_thinking=True, reasoning_effort="none").complete([{"role": "user", "content": "x"}])
    assert client.calls[0]["reasoning_effort"] == "none" and client.calls[0]["extra_body"] == {"enable_thinking": False}
    assert result["content"] == '{"ok": true}'


async def test_a_gateway_that_rejects_it_is_retried_once_without_it_and_remembered():
    client = _FakeClient(reject_effort=True)
    provider = _provider(client, reasoning_effort="none")
    assert (await provider.complete([{"role": "user", "content": "x"}]))["content"] == '{"ok": true}'
    assert ["reasoning_effort" in c for c in client.calls] == [True, False]
    await provider.complete([{"role": "user", "content": "y"}])
    assert "reasoning_effort" not in client.calls[2]  # not re-sent: no wasted failed round-trip per call


# --- Wire level: a real AsyncOpenAI client over a mock HTTP transport, so the assertions are on the JSON body that would
# --- actually reach the gateway (not on the kwargs handed to a faked client method).

import json

from openai import AsyncOpenAI


def _wire_provider(bodies: list[dict], **kwargs) -> OpenAICompatibleLLMProvider:
    sse = (
        'data: {"id":"1","object":"chat.completion.chunk","created":0,"model":"m","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":null}]}\n\n'
        'data: {"id":"1","object":"chat.completion.chunk","created":0,"model":"m","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
        "data: [DONE]\n\n"
    )
    completion = {
        "id": "1", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if body.get("stream"):
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse)
        return httpx.Response(200, json=completion)

    provider = OpenAICompatibleLLMProvider(base_url="https://gw.example/v1", api_key="k", model="m", **kwargs)
    provider._client = AsyncOpenAI(base_url="https://gw.example/v1", api_key="k", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return provider


_MSGS = [{"role": "user", "content": "x"}]


@pytest.mark.parametrize("effort", ["none", "minimal", "low", "medium", "high", "xhigh", "max"])
async def test_wire_streaming_sends_the_per_call_effort_verbatim(effort):
    bodies: list[dict] = []
    events = [e async for e in _wire_provider(bodies).stream_chat(_MSGS, reasoning_effort=effort)]
    assert bodies[0]["reasoning_effort"] == effort
    assert "".join(e["delta"] for e in events if e["type"] == "content") == "hi"


async def test_wire_streaming_omits_the_field_when_nobody_chose_one():
    bodies: list[dict] = []
    [e async for e in _wire_provider(bodies).stream_chat(_MSGS)]
    assert "reasoning_effort" not in bodies[0]


async def test_wire_streaming_per_call_effort_beats_the_provider_default():
    bodies: list[dict] = []
    [e async for e in _wire_provider(bodies, reasoning_effort="low").stream_chat(_MSGS, reasoning_effort="high")]
    [e async for e in _wire_provider(bodies, reasoning_effort="low").stream_chat(_MSGS)]
    assert [b["reasoning_effort"] for b in bodies] == ["high", "low"]


async def test_wire_complete_sends_the_provider_effort():
    bodies: list[dict] = []
    await _wire_provider(bodies, reasoning_effort="none").complete(_MSGS)
    assert bodies[0]["reasoning_effort"] == "none"
