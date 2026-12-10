"""Structured output schema for the LLM reply (PLAN.md §9) and a tolerant parser for it."""
import json
import logging
import re
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

# Strict-mode friendly: every property required, additionalProperties false everywhere.
RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "description": "Conversational reply shown to the user"},
        "trades": {
            "type": "array",
            "description": "Market orders to execute now; empty if none",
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
            "description": "Watchlist additions/removals to apply now; empty if none",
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

RESPONSE_FORMAT: dict = {
    "type": "json_schema",
    "json_schema": {"name": "finally_chat_response", "strict": True, "schema": RESPONSE_SCHEMA},
}


class ParseError(ValueError):
    """The LLM output is not usable at all (not JSON, not an object, no message)."""


@dataclass
class TradeRequest:
    ticker: str
    side: str
    quantity: float


@dataclass
class WatchlistRequest:
    ticker: str
    action: str


@dataclass
class ChatPlan:
    message: str
    trades: list[TradeRequest] = field(default_factory=list)
    watchlist_changes: list[WatchlistRequest] = field(default_factory=list)


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def parse_response(content: str | None) -> ChatPlan:
    """Parse the model's JSON. Tolerant: code fences are stripped, a missing or null array
    is treated as empty, and individual malformed items are skipped (logged). Raises
    ParseError only when there is no usable `message`."""
    if not content or not content.strip():
        raise ParseError("empty response")
    text = content.strip()
    if m := _FENCE_RE.match(text):
        text = m.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ParseError(f"invalid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ParseError("response is not a JSON object")
    message = data.get("message")
    if not isinstance(message, str):
        raise ParseError("missing 'message'")
    return ChatPlan(
        message=message,
        trades=[t for t in map(_trade, _array(data, "trades")) if t],
        watchlist_changes=[w for w in map(_watch, _array(data, "watchlist_changes")) if w],
    )


def _array(data: dict, key: str) -> list:
    value = data.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        log.warning("LLM %s is not an array; ignored", key)
        return []
    return value


def _trade(item) -> TradeRequest | None:
    try:
        ticker, side = item["ticker"], str(item["side"]).strip().lower()
        quantity = item["quantity"]
        if not isinstance(ticker, str) or side not in ("buy", "sell") or isinstance(quantity, bool):
            raise ValueError
        return TradeRequest(ticker, side, float(quantity))
    except (KeyError, TypeError, ValueError):
        log.warning("Skipping malformed LLM trade: %r", item)
        return None


def _watch(item) -> WatchlistRequest | None:
    try:
        ticker, action = item["ticker"], str(item["action"]).strip().lower()
        if not isinstance(ticker, str) or action not in ("add", "remove"):
            raise ValueError
        return WatchlistRequest(ticker, action)
    except (KeyError, TypeError, ValueError):
        log.warning("Skipping malformed LLM watchlist change: %r", item)
        return None
