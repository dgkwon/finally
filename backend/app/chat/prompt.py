"""Prompt construction: system prompt, portfolio context and conversation history (PLAN.md §9)."""
import json

AI_UNAVAILABLE_PREFIX = "AI assistant unavailable"
AI_UNAVAILABLE_MESSAGE = f"{AI_UNAVAILABLE_PREFIX} — check OPENROUTER_API_KEY."

HISTORY_LIMIT = 20

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant inside a simulated trading workstation \
(virtual money, market orders only, instant fills at the current price, no fees).

You can:
- Analyze the user's portfolio composition, risk concentration and P&L.
- Suggest trades with brief, data-driven reasoning.
- Execute trades when the user asks for them or agrees to a suggestion, by listing them in `trades`.
- Manage the watchlist proactively by listing changes in `watchlist_changes`.

Rules:
- Only tickers on the watchlist or currently held have a live price and can be traded. To trade \
another symbol, add it to the watchlist in the same response (watchlist changes run before trades).
- Quantities are numbers of shares (fractional allowed) and must be greater than 0. A buy needs \
enough cash; a sell cannot exceed the shares held.
- Do not place trades the user has not asked for or agreed to.
- Your message is written BEFORE the actions run, so you cannot know whether they succeed or the \
fill price. Phrase trades and watchlist changes as intent ("Placing a buy for 5 NVDA", "Adding PYPL \
to your watchlist"), never as completed results with prices. The app shows the real results.
- Earlier assistant turns may end with "[actions: ...]" summarizing what actually happened; use it.
- Be concise and data-driven. Plain text, no markdown tables.
- Always respond with valid JSON matching the schema: message, trades, watchlist_changes \
(use empty arrays when there are no actions)."""


def _r(x: float | None, nd: int = 2):
    return None if x is None else round(x, nd)


def portfolio_context(portfolio: dict, watchlist: list[dict]) -> str:
    """Compact JSON snapshot of the user's account for the model."""
    ctx = {
        "cash_balance": _r(portfolio.get("cash_balance")),
        "positions_value": _r(portfolio.get("positions_value")),
        "total_value": _r(portfolio.get("total_value")),
        "unrealized_pnl": _r(portfolio.get("unrealized_pnl")),
        "positions": [
            {
                "ticker": p["ticker"],
                "quantity": _r(p.get("quantity"), 4),
                "avg_cost": _r(p.get("avg_cost")),
                "current_price": _r(p.get("current_price")),
                "market_value": _r(p.get("market_value")),
                "unrealized_pnl": _r(p.get("unrealized_pnl")),
                "unrealized_pnl_pct": _r(p.get("unrealized_pnl_pct")),
            }
            for p in portfolio.get("positions", [])
        ],
        "watchlist": [
            {"ticker": w["ticker"], "price": _r(w.get("price")), "change_pct": _r(w.get("change_pct"))}
            for w in watchlist
        ],
    }
    return "Current portfolio and watchlist (live prices, USD):\n" + json.dumps(ctx)


def _fmt_qty(q) -> str:
    try:
        return f"{float(q):.4f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(q)


def summarize_action(a: dict) -> str:
    """e.g. 'buy 5 NVDA executed @875.20', 'sell 3 TSLA failed: Insufficient shares: hold 0'."""
    if a.get("type") == "trade":
        head = f"{a.get('side')} {_fmt_qty(a.get('quantity'))} {a.get('ticker')}"
        if a.get("status") == "executed":
            price = a.get("price")
            return f"{head} executed" + (f" @{price:.2f}" if isinstance(price, (int, float)) else "")
    else:
        head = f"watchlist {a.get('action')} {a.get('ticker')}"
        if a.get("status") == "executed":
            return f"{head} executed"
    return f"{head} failed: {a.get('error', 'unknown error')}"


def history_messages(history: list[dict]) -> list[dict]:
    """Stored chat rows -> LLM messages. Fallback replies are dropped (the user turn before them
    stays); assistant turns get a compact action-results summary appended."""
    out = []
    for m in history:
        role, content = m["role"], m["content"]
        if role == "assistant":
            if content.startswith(AI_UNAVAILABLE_PREFIX):
                continue
            if m.get("actions"):
                content += "\n[actions: " + "; ".join(map(summarize_action, m["actions"])) + "]"
        elif role != "user":
            continue
        out.append({"role": role, "content": content})
    return out


def build_messages(portfolio: dict, watchlist: list[dict], history: list[dict], user_message: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": portfolio_context(portfolio, watchlist)},
        *history_messages(history),
        {"role": "user", "content": user_message},
    ]
