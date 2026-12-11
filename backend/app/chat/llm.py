"""LLM structured output: schema, tolerant parser, deterministic mock and the real call
(LiteLLM -> OpenRouter -> Cerebras, PLAN.md §9)."""
import asyncio
import importlib
import json
import logging
import os
import re
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
LLM_TIMEOUT = 30

# Strict schema: every field required, additionalProperties false on every object.
RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "trades": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "side": {"type": "string", "enum": ["buy", "sell"]},
                    "quantity": {"type": "number"},
                },
                "required": ["ticker", "side", "quantity"],
                "additionalProperties": False,
            },
        },
        "watchlist_changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "action": {"type": "string", "enum": ["add", "remove"]},
                },
                "required": ["ticker", "action"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["message", "trades", "watchlist_changes"],
    "additionalProperties": False,
}
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {"name": "finally_response", "strict": True, "schema": RESPONSE_SCHEMA},
}


class LLMError(Exception):
    """The LLM could not be called or its reply could not be parsed.
    `auth` is True when the provider rejected the API key."""

    def __init__(self, message: str, *, auth: bool = False) -> None:
        super().__init__(message)
        self.auth = auth


@dataclass(slots=True)
class LLMReply:
    message: str
    trades: list[dict] = field(default_factory=list)              # {ticker, side, quantity}
    watchlist_changes: list[dict] = field(default_factory=list)   # {ticker, action}


def parse_reply(raw: str | None) -> LLMReply:
    """Parse the structured JSON. Missing arrays count as empty; individual malformed
    items are dropped (logged). A non-object reply or a missing message raises LLMError."""
    if not raw or not raw.strip():
        raise LLMError("empty LLM response")
    text = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError(f"LLM response is not JSON: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("message"), str):
        raise LLMError("LLM response has no 'message' string")

    trades = []
    for t in data.get("trades") or []:
        if (isinstance(t, dict) and isinstance(t.get("ticker"), str) and t.get("side") in ("buy", "sell")
                and isinstance(t.get("quantity"), (int, float)) and not isinstance(t.get("quantity"), bool)):
            trades.append({"ticker": t["ticker"], "side": t["side"], "quantity": t["quantity"]})
        else:
            log.warning("Dropping malformed trade from LLM: %r", t)
    changes = []
    for w in data.get("watchlist_changes") or []:
        if isinstance(w, dict) and isinstance(w.get("ticker"), str) and w.get("action") in ("add", "remove"):
            changes.append({"ticker": w["ticker"], "action": w["action"]})
        else:
            log.warning("Dropping malformed watchlist change from LLM: %r", w)
    return LLMReply(data["message"], trades, changes)


# ---- mock mode (LLM_MOCK=true) ----

_BUY = re.compile(r"^\s*buy\s+(\d+(?:\.\d+)?)\s+([A-Za-z.]+)\s*$", re.I)
_SELL = re.compile(r"^\s*sell\s+(\d+(?:\.\d+)?)\s+([A-Za-z.]+)\s*$", re.I)
_ADD = re.compile(r"^\s*(?:add|watch)\s+([A-Za-z.]+)\s*$", re.I)
_REMOVE = re.compile(r"^\s*remove\s+([A-Za-z.]+)\s*$", re.I)
MOCK_DEFAULT = "Mock response: I'm FinAlly, your AI trading assistant."


def is_mock_mode() -> bool:
    return os.getenv("LLM_MOCK", "").strip().lower() == "true"


def mock_reply(message: str) -> LLMReply:
    if m := _BUY.match(message):
        qty, sym = m.group(1), m.group(2).strip().upper()
        return LLMReply(f"Mock: buying {qty} {sym}", [{"ticker": m.group(2), "side": "buy", "quantity": float(qty)}])
    if m := _SELL.match(message):
        qty, sym = m.group(1), m.group(2).strip().upper()
        return LLMReply(f"Mock: selling {qty} {sym}", [{"ticker": m.group(2), "side": "sell", "quantity": float(qty)}])
    if m := _ADD.match(message):
        sym = m.group(1).strip().upper()
        return LLMReply(f"Mock: adding {sym} to watchlist", [], [{"ticker": m.group(1), "action": "add"}])
    if m := _REMOVE.match(message):
        sym = m.group(1).strip().upper()
        return LLMReply(f"Mock: removing {sym} from watchlist", [], [{"ticker": m.group(1), "action": "remove"}])
    return LLMReply(MOCK_DEFAULT)


# ---- real call ----

async def load_litellm():
    """litellm takes many seconds to import. Import it in a worker thread so the event loop
    (SSE streams, snapshot task) never stalls; later calls hit the module cache."""
    return await asyncio.to_thread(importlib.import_module, "litellm")


async def warm_up() -> None:
    """Started in the background at startup when the real LLM will be used."""
    if is_mock_mode() or not os.getenv("OPENROUTER_API_KEY", "").strip():
        return
    try:
        await load_litellm()
        log.info("litellm loaded")
    except Exception:
        log.exception("Could not import litellm; chat will fall back")

async def call_llm(messages: list[dict]) -> LLMReply:
    """One async structured-output call. Raises LLMError on any failure."""
    try:
        litellm = await load_litellm()
        response = await litellm.acompletion(
            model=MODEL, messages=messages, response_format=RESPONSE_FORMAT,
            reasoning_effort="low", extra_body=EXTRA_BODY, timeout=LLM_TIMEOUT,
        )
        content = response.choices[0].message.content
    except Exception as e:  # network, auth, timeout, provider errors
        raise LLMError(f"LLM call failed: {type(e).__name__}: {e}",
                       auth=type(e).__name__ == "AuthenticationError") from e
    return parse_reply(content)
