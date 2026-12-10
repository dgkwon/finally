"""Deterministic mock LLM (LLM_MOCK=true), PLAN.md §9. Anchored, case-insensitive, whole message."""
import re

from .schema import ChatPlan, TradeRequest, WatchlistRequest

_BUY = re.compile(r"^\s*buy\s+(\d+(?:\.\d+)?)\s+([A-Za-z.]+)\s*$", re.IGNORECASE)
_SELL = re.compile(r"^\s*sell\s+(\d+(?:\.\d+)?)\s+([A-Za-z.]+)\s*$", re.IGNORECASE)
_ADD = re.compile(r"^\s*(?:add|watch)\s+([A-Za-z.]+)\s*$", re.IGNORECASE)
_REMOVE = re.compile(r"^\s*remove\s+([A-Za-z.]+)\s*$", re.IGNORECASE)

DEFAULT_REPLY = "Mock response: I'm FinAlly, your AI trading assistant."


def mock_plan(message: str) -> ChatPlan:
    """The captured ticker goes on as-is; invalid symbols fail later in normal validation."""
    if m := _BUY.fullmatch(message):
        qty, ticker = m.groups()
        return ChatPlan(f"Mock: buying {qty} {ticker.strip().upper()}",
                        trades=[TradeRequest(ticker, "buy", float(qty))])
    if m := _SELL.fullmatch(message):
        qty, ticker = m.groups()
        return ChatPlan(f"Mock: selling {qty} {ticker.strip().upper()}",
                        trades=[TradeRequest(ticker, "sell", float(qty))])
    if m := _ADD.fullmatch(message):
        ticker = m.group(1)
        return ChatPlan(f"Mock: adding {ticker.strip().upper()} to watchlist",
                        watchlist_changes=[WatchlistRequest(ticker, "add")])
    if m := _REMOVE.fullmatch(message):
        ticker = m.group(1)
        return ChatPlan(f"Mock: removing {ticker.strip().upper()} from watchlist",
                        watchlist_changes=[WatchlistRequest(ticker, "remove")])
    return ChatPlan(DEFAULT_REPLY)
