"""Every paid call of the pilot goes through here, under a hard USD cap recorded in eval/correspondence_pilot/ledger.jsonl.

Before a call its worst-case cost is reserved; if spent + reserved would pass the cap, the call is refused. A call that
fails is charged at its worst case (the gateway may have billed it).
"""

import json
import threading

import httpx

from common import OUT, ROOT

CAP_USD = 0.85  # the user's limit is 1 USD; the rest is margin for price uncertainty
PRICES = {"qwen3.8-flash": (0.15, 0.47), "text-embedding-3-large": (0.13, 0.13)}  # USD / 1M tokens (model_prices seed)
ENV = dict(
    line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines() if "=" in line and not line.startswith("#")
)
ENV = {k.strip(): v.strip().strip("\"'") for k, v in ENV.items()}
LEDGER = OUT / "ledger.jsonl"


class BudgetExceeded(RuntimeError):
    pass


_lock = threading.Lock()
_reserved = 0.0
_spent = sum(json.loads(l)["usd"] for l in LEDGER.read_text().splitlines()) if LEDGER.exists() else 0.0


def spent() -> float:
    return _spent


def _cost(model: str, tokens_in: float, tokens_out: float) -> float:
    price_in, price_out = PRICES[model]
    return (tokens_in * price_in + tokens_out * price_out) / 1e6


def _call(purpose: str, model: str, path: str, body: dict, est_in: int, max_out: int) -> dict:
    global _reserved, _spent
    worst = _cost(model, est_in, max_out)
    with _lock:
        if _spent + _reserved + worst > CAP_USD:
            raise BudgetExceeded(f"cap {CAP_USD} USD: spent {_spent:.4f}")
        _reserved += worst
    record = {"purpose": purpose, "model": model, "usd": worst, "in": est_in, "out": max_out, "ok": False}
    try:
        response = httpx.post(ENV["LLM_API_BASE_URL"].rstrip("/") + path, json={"model": model, **body}, timeout=120,
                              headers={"Authorization": f"Bearer {ENV['LLM_API_KEY']}"})
        response.raise_for_status()
        data = response.json()
        usage = data.get("usage") or {}
        if usage:
            tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0) or 0
            record.update(usd=_cost(model, tokens_in, tokens_out), ok=True, **{"in": tokens_in, "out": tokens_out})
        return data
    finally:
        with _lock:
            _reserved -= worst
            _spent += record["usd"]
            with LEDGER.open("a") as handle:
                handle.write(json.dumps(record) + "\n")


def chat(purpose: str, content, max_tokens: int, est_in: int, json_mode: bool = False) -> str:
    body = {"messages": [{"role": "user", "content": content}], "max_tokens": max_tokens, "temperature": 0,
            "reasoning_effort": "none"}  # enable_thinking=False is ignored by the gateway
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = _call(purpose, "qwen3.8-flash", "/chat/completions", body, est_in, max_tokens)
    return data["choices"][0]["message"].get("content") or ""


def embed(texts: list[str]) -> list[list[float]]:
    data = _call("embedding", "text-embedding-3-large", "/embeddings", {"input": texts, "dimensions": 1536},
                 sum(len(t) for t in texts), 0)
    return [item["embedding"] for item in sorted(data["data"], key=lambda d: d["index"])]


def account_usage() -> float:
    """The gateway's own running total (OpenAI-style, cents), used to cross-check the ledger."""
    response = httpx.get(ENV["LLM_API_BASE_URL"].rstrip("/") + "/dashboard/billing/usage", timeout=30,
                         headers={"Authorization": f"Bearer {ENV['LLM_API_KEY']}"})
    return response.json()["total_usage"]
