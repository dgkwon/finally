"""The chat flow (PLAN.md §9): context, history, one LLM call, auto-execution, persistence."""
import json
import logging
import os

from app.db import USER_ID, Database, new_id, now_iso
from app.market import MarketDataSource, PriceCache
from app.portfolio import TradeError, execute_trade, fmt_qty, get_portfolio
from app.watchlist import (NotOnWatchlistError, WatchlistError, add_to_watchlist,
                           list_watchlist, remove_from_watchlist)

from .llm import LLMError, LLMReply, call_llm, is_mock_mode, mock_reply

log = logging.getLogger(__name__)

FALLBACK_PREFIX = "AI assistant unavailable"
FALLBACK_NO_KEY = f"{FALLBACK_PREFIX} — check OPENROUTER_API_KEY."
FALLBACK_ERROR = f"{FALLBACK_PREFIX} — the AI service failed to respond. Please try again."
LLM_HISTORY_LIMIT = 20
UI_HISTORY_LIMIT = 100

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant inside a simulated trading workstation (fake money, zero stakes).

You can:
- Analyze the user's portfolio composition, risk concentration and P&L.
- Suggest trades with brief reasoning.
- Execute market-order trades when the user asks for them or agrees to a suggestion, by listing them in "trades".
- Manage the watchlist proactively by listing changes in "watchlist_changes" (actions "add" / "remove").

Rules:
- Only trade tickers that have a live price (watchlist or held positions). To trade a new ticker, add it to the watchlist in the same reply; watchlist changes run before trades.
- Buys need enough cash; sells need enough shares. Quantities may be fractional.
- Your message is written BEFORE the actions run, so phrase trades and watchlist changes as intent ("Placing a buy for 5 NVDA", "Adding PYPL to your watchlist"), never as completed results ("PYPL has been added", "Bought 5 NVDA at ..."), and never quote a fill price. The system shows the real results under your message.
- Do not execute trades the user did not ask for or agree to.
- Be concise and data-driven. Use the portfolio context below; do not invent prices.
- Always respond with JSON matching the required schema: "message", "trades", "watchlist_changes" (use empty arrays when there is nothing to do)."""


# ---- persistence ----

def _row_to_message(row) -> dict:
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "actions": json.loads(row["actions"]) if row["actions"] is not None else None,
        "created_at": row["created_at"],
    }


def _store(db: Database, role: str, content: str, actions: list[dict] | None,
           user_id: str = USER_ID) -> dict:
    msg = {"id": new_id(), "role": role, "content": content, "actions": actions, "created_at": now_iso()}
    with db.connect() as conn:
        conn.execute("INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
                     "VALUES (?, ?, ?, ?, ?, ?)",
                     (msg["id"], user_id, role, content,
                      json.dumps(actions) if actions is not None else None, msg["created_at"]))
    return msg


def recent_messages(db: Database, limit: int, user_id: str = USER_ID) -> list[dict]:
    """The last `limit` messages, oldest first."""
    with db.connect() as conn:
        rows = conn.execute("SELECT id, role, content, actions, created_at FROM chat_messages "
                            "WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                            (user_id, limit)).fetchall()
    return [_row_to_message(r) for r in reversed(rows)]


# ---- prompt construction ----

def summarize_actions(actions: list[dict]) -> str:
    """e.g. '[actions: buy 5 NVDA executed @875.20; sell 3 TSLA failed: Insufficient shares: hold 0]'"""
    parts = []
    for a in actions:
        if a["type"] == "trade":
            head = f"{a['side']} {fmt_qty(float(a['quantity']))} {a['ticker']}"
        else:
            head = f"watchlist {a['action']} {a['ticker']}"
        if a["status"] == "executed":
            parts.append(f"{head} executed" + (f" @{a['price']:.2f}" if "price" in a else ""))
        else:
            parts.append(f"{head} failed: {a.get('error', '')}")
    return f"[actions: {'; '.join(parts)}]"


def build_history(messages: list[dict]) -> list[dict]:
    """LLM history: fallback replies are left out; assistant turns get an action summary."""
    out = []
    for m in messages:
        if m["role"] == "assistant":
            if m["content"].startswith(FALLBACK_PREFIX):
                continue
            content = m["content"]
            if m["actions"]:
                content = f"{content}\n{summarize_actions(m['actions'])}"
            out.append({"role": "assistant", "content": content})
        else:
            out.append({"role": "user", "content": m["content"]})
    return out


def portfolio_context(db: Database, cache: PriceCache) -> str:
    p = get_portfolio(db, cache)
    lines = [
        f"Cash: ${p['cash_balance']:.2f}",
        f"Positions value: ${p['positions_value']:.2f}",
        f"Total portfolio value: ${p['total_value']:.2f}",
        f"Unrealized P&L: ${p['unrealized_pnl']:.2f}",
        "Positions:" if p["positions"] else "Positions: none",
    ]
    total = p["total_value"] or 1
    for pos in p["positions"]:
        lines.append(
            f"- {pos['ticker']}: {fmt_qty(pos['quantity'])} sh, avg ${pos['avg_cost']:.2f}, "
            f"now ${pos['current_price']:.2f}, value ${pos['market_value']:.2f} "
            f"({pos['market_value'] / total * 100:.1f}% of portfolio), "
            f"P&L ${pos['unrealized_pnl']:.2f} ({pos['unrealized_pnl_pct']:.2f}%)")
    lines.append("Watchlist:")
    for w in list_watchlist(db, cache):
        if w["price"] is None:
            lines.append(f"- {w['ticker']}: no price yet")
        else:
            lines.append(f"- {w['ticker']}: ${w['price']:.2f} ({w['change_pct']:+.2f}% today)")
    return "\n".join(lines)


# ---- execution ----

async def execute_actions(db: Database, cache: PriceCache, market: MarketDataSource,
                          reply: LLMReply) -> list[dict]:
    """Watchlist changes first, then trades, in order. Each succeeds or fails independently."""
    results: list[dict] = []
    for w in reply.watchlist_changes:
        res = {"type": "watchlist", "ticker": w["ticker"].strip().upper(), "action": w["action"]}
        try:
            if w["action"] == "add":
                res["ticker"] = (await add_to_watchlist(db, cache, market, w["ticker"]))["ticker"]
            else:
                res["ticker"] = await remove_from_watchlist(db, market, w["ticker"])
            res["status"] = "executed"
        except (WatchlistError, NotOnWatchlistError) as e:
            res.update(status="failed", error=str(e))
        except Exception as e:
            log.exception("Watchlist action failed unexpectedly: %r", w)
            res.update(status="failed", error=f"Unexpected error: {type(e).__name__}")
        results.append(res)
    for t in reply.trades:
        res = {"type": "trade", "ticker": t["ticker"].strip().upper(), "side": t["side"],
               "quantity": t["quantity"]}
        try:
            trade = await execute_trade(db, cache, market, t["ticker"], t["quantity"], t["side"])
            res.update(ticker=trade.ticker, quantity=trade.quantity, status="executed", price=trade.price)
        except TradeError as e:
            res.update(status="failed", error=str(e))
        except Exception as e:
            log.exception("Trade action failed unexpectedly: %r", t)
            res.update(status="failed", error=f"Unexpected error: {type(e).__name__}")
        results.append(res)
    return results


async def handle_message(db: Database, cache: PriceCache, market: MarketDataSource, text: str) -> dict:
    """Never raises for LLM problems: failures become a stored fallback reply."""
    history = build_history(recent_messages(db, LLM_HISTORY_LIMIT))
    _store(db, "user", text, None)

    reply: LLMReply | None = None
    fallback = FALLBACK_ERROR
    if is_mock_mode():
        reply = mock_reply(text)
    elif not os.getenv("OPENROUTER_API_KEY", "").strip():
        fallback = FALLBACK_NO_KEY
        log.warning("Chat unavailable: OPENROUTER_API_KEY is not set")
    else:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": f"Current portfolio context:\n{portfolio_context(db, cache)}"},
            *history,
            {"role": "user", "content": text},
        ]
        try:
            reply = await call_llm(messages)
        except LLMError as e:
            log.warning("Chat fallback: %s", e)
            if e.auth:
                fallback = FALLBACK_NO_KEY

    if reply is None:
        return _store(db, "assistant", fallback, [])
    actions = await execute_actions(db, cache, market, reply)
    return _store(db, "assistant", reply.message, actions)
