import json

from app.chat.prompt import (
    AI_UNAVAILABLE_MESSAGE, AI_UNAVAILABLE_PREFIX, SYSTEM_PROMPT, build_messages, history_messages,
    portfolio_context, summarize_action,
)

PORTFOLIO = {
    "cash_balance": 8095.0, "positions_value": 1912.4, "total_value": 10007.4, "unrealized_pnl": 7.4,
    "positions": [{"ticker": "AAPL", "quantity": 10.0, "avg_cost": 190.5, "current_price": 191.24,
                   "market_value": 1912.4, "unrealized_pnl": 7.4, "unrealized_pnl_pct": 0.388}],
}
WATCHLIST = [{"ticker": "AAPL", "price": 191.24, "session_open": 189.5, "change_pct": 0.918,
              "added_at": "x"},
             {"ticker": "PYPL", "price": None, "session_open": None, "change_pct": None, "added_at": "y"}]


def test_fallback_message_has_prefix():
    assert AI_UNAVAILABLE_MESSAGE.startswith(AI_UNAVAILABLE_PREFIX)
    assert AI_UNAVAILABLE_PREFIX == "AI assistant unavailable"


def test_portfolio_context_contains_account_data():
    text = portfolio_context(PORTFOLIO, WATCHLIST)
    data = json.loads(text.split("\n", 1)[1])
    assert data["cash_balance"] == 8095.0
    assert data["positions"][0]["ticker"] == "AAPL"
    assert data["watchlist"][1] == {"ticker": "PYPL", "price": None, "change_pct": None}


def test_summarize_actions():
    assert summarize_action({"type": "trade", "ticker": "NVDA", "side": "buy", "quantity": 5,
                             "status": "executed", "price": 875.2}) == "buy 5 NVDA executed @875.20"
    assert summarize_action({"type": "trade", "ticker": "TSLA", "side": "sell", "quantity": 3,
                             "status": "failed", "error": "Insufficient shares: hold 0"}) \
        == "sell 3 TSLA failed: Insufficient shares: hold 0"
    assert summarize_action({"type": "trade", "ticker": "X", "side": "buy", "quantity": 0.12345,
                             "status": "executed", "price": 1}) == "buy 0.1235 X executed @1.00"
    assert summarize_action({"type": "watchlist", "ticker": "PYPL", "action": "add",
                             "status": "executed"}) == "watchlist add PYPL executed"
    assert summarize_action({"type": "watchlist", "ticker": "ZZ", "action": "remove", "status": "failed",
                             "error": "ZZ is not on the watchlist"}) \
        == "watchlist remove ZZ failed: ZZ is not on the watchlist"


def test_history_appends_summaries_and_drops_fallbacks():
    history = [
        {"role": "user", "content": "buy 5 NVDA", "actions": None},
        {"role": "assistant", "content": "Placing a buy for 5 NVDA", "actions": [
            {"type": "trade", "ticker": "NVDA", "side": "buy", "quantity": 5, "status": "executed",
             "price": 875.2}]},
        {"role": "user", "content": "how am I doing?", "actions": None},
        {"role": "assistant", "content": AI_UNAVAILABLE_MESSAGE, "actions": []},
        {"role": "user", "content": "hello?", "actions": None},
        {"role": "assistant", "content": "Hi.", "actions": []},
    ]
    out = history_messages(history)
    assert out == [
        {"role": "user", "content": "buy 5 NVDA"},
        {"role": "assistant", "content": "Placing a buy for 5 NVDA\n[actions: buy 5 NVDA executed @875.20]"},
        {"role": "user", "content": "how am I doing?"},
        {"role": "user", "content": "hello?"},
        {"role": "assistant", "content": "Hi."},
    ]


def test_build_messages_order():
    msgs = build_messages(PORTFOLIO, WATCHLIST, [{"role": "user", "content": "earlier", "actions": None}],
                          "now")
    assert msgs[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert msgs[1]["role"] == "system" and "8095" in msgs[1]["content"]
    assert msgs[2] == {"role": "user", "content": "earlier"}
    assert msgs[-1] == {"role": "user", "content": "now"}
    assert "FinAlly" in SYSTEM_PROMPT
