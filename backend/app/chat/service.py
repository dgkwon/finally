"""Chat flow (PLAN.md §9): context -> one LLM (or mock) call -> execute actions -> store -> reply."""
import logging
import os
from contextlib import closing

from app import db, services
from app.market import InvalidTickerError, normalize_ticker
from app.services.errors import ServiceError

from . import llm
from .mock import mock_plan
from .prompt import AI_UNAVAILABLE_MESSAGE, HISTORY_LIMIT, build_messages
from .schema import ChatPlan, TradeRequest, WatchlistRequest

log = logging.getLogger(__name__)


def mock_enabled() -> bool:
    return os.environ.get("LLM_MOCK", "").strip().lower() == "true"


async def preload_llm() -> None:
    """Warm up the LLM client (imports litellm off the event loop). No-op in mock mode or
    without an API key. Safe to run as a fire-and-forget startup task; never raises."""
    if mock_enabled() or not os.environ.get("OPENROUTER_API_KEY", "").strip():
        return
    try:
        await llm.preload()
    except Exception:
        log.exception("Preloading litellm failed; the first chat will retry")


def chat_history(limit: int = 100) -> list[dict]:
    """The last `limit` messages, oldest first, in the §8 /api/chat shape."""
    with closing(db.connect()) as conn:
        return db.list_chat_messages(conn, limit)


def _display_ticker(raw: str) -> str:
    try:
        return normalize_ticker(raw)
    except InvalidTickerError as e:
        return e.ticker


def _error_text(e: Exception) -> str:
    if isinstance(e, ServiceError):
        return e.detail
    if isinstance(e, InvalidTickerError):
        return str(e)
    log.exception("Unexpected error executing chat action")
    return "Unexpected error"


async def _run_watchlist(w: WatchlistRequest, *, cache, market) -> dict:
    result = {"type": "watchlist", "ticker": _display_ticker(w.ticker), "action": w.action}
    try:
        if w.action == "add":
            entry = await services.add_watchlist_ticker(w.ticker, cache=cache, market=market)
            result["ticker"] = entry["ticker"]
        else:
            await services.remove_watchlist_ticker(w.ticker, cache=cache, market=market)
        result["status"] = "executed"
    except Exception as e:  # each action fails independently
        result.update(status="failed", error=_error_text(e))
    return result


async def _run_trade(t: TradeRequest, *, cache, market) -> dict:
    result = {"type": "trade", "ticker": _display_ticker(t.ticker), "side": t.side, "quantity": t.quantity}
    try:
        trade = await services.execute_trade(t.ticker, t.quantity, t.side, cache=cache, market=market)
        result.update(ticker=trade["ticker"], quantity=trade["quantity"], status="executed",
                      price=trade["price"])
    except Exception as e:
        result.update(status="failed", error=_error_text(e))
    return result


async def execute_plan(plan: ChatPlan, *, cache, market) -> list[dict]:
    """Watchlist changes first, then trades, each in the order given and independently."""
    actions = [await _run_watchlist(w, cache=cache, market=market) for w in plan.watchlist_changes]
    actions += [await _run_trade(t, cache=cache, market=market) for t in plan.trades]
    return actions


async def _get_plan(message: str, *, cache, history: list[dict]) -> ChatPlan | None:
    """The structured reply, or None if the LLM is unavailable or its output unusable."""
    if mock_enabled():
        return mock_plan(message)
    try:
        messages = build_messages(services.get_portfolio(cache), services.list_watchlist(cache),
                                  history, message)
        return await llm.call_llm(messages)
    except Exception as e:  # never a 500 for LLM problems
        log.warning("LLM call failed (%s): %s", type(e).__name__, str(e)[:300])
        return None


async def handle_chat(message: str, *, cache, market) -> dict:
    """Returns the stored assistant message in the §8 /api/chat shape."""
    with closing(db.connect()) as conn:
        history = db.list_chat_messages(conn, HISTORY_LIMIT)
        db.insert_chat_message(conn, "user", message, None)

    plan = await _get_plan(message, cache=cache, history=history)
    if plan is None:
        content, actions = AI_UNAVAILABLE_MESSAGE, []
    else:
        content, actions = plan.message, await execute_plan(plan, cache=cache, market=market)

    with closing(db.connect()) as conn:
        return db.insert_chat_message(conn, "assistant", content, actions)
