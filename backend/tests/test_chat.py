"""LLM parsing, mock patterns, action execution and the chat flow (PLAN.md §9)."""
import json

import pytest

from app.chat import llm, service
from app.chat.llm import LLMError, LLMReply, RESPONSE_SCHEMA, mock_reply, parse_reply
from app.chat.service import (FALLBACK_PREFIX, build_history, execute_actions, handle_message,
                              recent_messages, summarize_actions)
from app.portfolio import execute_trade

# ---- schema & parser ----


def test_schema_is_strict():
    def walk(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
            for p in node["properties"].values():
                walk(p)
        if node.get("type") == "array":
            walk(node["items"])
    walk(RESPONSE_SCHEMA)


def test_parse_full_reply():
    r = parse_reply(json.dumps({"message": "hi", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 2}],
                                "watchlist_changes": [{"ticker": "PYPL", "action": "add"}]}))
    assert r.message == "hi" and r.trades[0]["quantity"] == 2 and r.watchlist_changes[0]["action"] == "add"


def test_parse_tolerates_missing_arrays_and_fences():
    r = parse_reply('```json\n{"message": "only text"}\n```')
    assert (r.message, r.trades, r.watchlist_changes) == ("only text", [], [])


def test_parse_drops_malformed_items():
    r = parse_reply(json.dumps({"message": "m", "trades": [{"ticker": "A", "side": "hold", "quantity": 1},
                                                           {"ticker": "B", "side": "buy", "quantity": "x"},
                                                           {"ticker": "C", "side": "sell", "quantity": True}],
                                "watchlist_changes": ["AAPL", {"ticker": "X", "action": "remove"}]}))
    assert r.trades == [] and r.watchlist_changes == [{"ticker": "X", "action": "remove"}]


@pytest.mark.parametrize("raw", [None, "", "not json", "[1,2]", '{"trades": []}', '{"message": 5}'])
def test_parse_malformed_raises(raw):
    with pytest.raises(LLMError):
        parse_reply(raw)


# ---- mock ----

@pytest.mark.parametrize("msg,expected", [
    ("buy 5 aapl", ("Mock: buying 5 AAPL", [{"ticker": "aapl", "side": "buy", "quantity": 5.0}], [])),
    ("  SELL 0.5 nflx ", ("Mock: selling 0.5 NFLX", [{"ticker": "nflx", "side": "sell", "quantity": 0.5}], [])),
    ("watch pypl", ("Mock: adding PYPL to watchlist", [], [{"ticker": "pypl", "action": "add"}])),
    ("Add brk.b", ("Mock: adding BRK.B to watchlist", [], [{"ticker": "brk.b", "action": "add"}])),
    ("remove TSLA", ("Mock: removing TSLA from watchlist", [], [{"ticker": "TSLA", "action": "remove"}])),
    ("please don't buy 5 AAPL", (llm.MOCK_DEFAULT, [], [])),
    ("buy AAPL", (llm.MOCK_DEFAULT, [], [])),
])
def test_mock_patterns(msg, expected):
    r = mock_reply(msg)
    assert (r.message, r.trades, r.watchlist_changes) == expected


# ---- execution ----

async def test_actions_watchlist_first_then_trades_independent(db, cache, market):
    reply = LLMReply("x",
                     trades=[{"ticker": "PYPL", "side": "buy", "quantity": 1},
                             {"ticker": "TSLA", "side": "sell", "quantity": 3},
                             {"ticker": "AAPL", "side": "buy", "quantity": 1}],
                     watchlist_changes=[{"ticker": "pypl", "action": "add"},
                                        {"ticker": "ZZZ", "action": "remove"},
                                        {"ticker": "1bad", "action": "add"}])
    res = await execute_actions(db, cache, market, reply)
    assert res[0] == {"type": "watchlist", "ticker": "PYPL", "action": "add", "status": "executed"}
    assert res[1]["status"] == "failed" and res[1]["error"] == "ZZZ is not on the watchlist"
    assert res[2]["error"] == "Invalid ticker: 1BAD"
    assert res[3] == {"type": "trade", "ticker": "PYPL", "side": "buy", "quantity": 1.0,
                      "status": "executed", "price": 100.0}   # added then traded in one reply
    assert res[4]["error"] == "Insufficient shares: hold 0" and "price" not in res[4]
    assert res[5]["status"] == "executed"


def test_summary_and_history_filtering():
    msgs = [
        {"role": "user", "content": "buy", "actions": None},
        {"role": "assistant", "content": f"{FALLBACK_PREFIX} — x", "actions": []},
        {"role": "user", "content": "buy 5 NVDA", "actions": None},
        {"role": "assistant", "content": "Placing", "actions": [
            {"type": "trade", "ticker": "NVDA", "side": "buy", "quantity": 5, "status": "executed", "price": 875.2},
            {"type": "trade", "ticker": "TSLA", "side": "sell", "quantity": 3, "status": "failed",
             "error": "Insufficient shares: hold 0"}]},
    ]
    h = build_history(msgs)
    assert [m["role"] for m in h] == ["user", "user", "assistant"]
    assert h[2]["content"].endswith(
        "[actions: buy 5 NVDA executed @875.20; sell 3 TSLA failed: Insufficient shares: hold 0]")
    assert summarize_actions([{"type": "watchlist", "ticker": "PYPL", "action": "add", "status": "executed"}]) \
        == "[actions: watchlist add PYPL executed]"


# ---- full flow ----

async def test_mock_mode_flow_persists(db, cache, market, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    msg = await handle_message(db, cache, market, "buy 1 AAPL")
    assert msg["role"] == "assistant" and msg["content"] == "Mock: buying 1 AAPL"
    assert msg["actions"][0]["status"] == "executed"
    hist = recent_messages(db, 100)
    assert [m["role"] for m in hist] == ["user", "assistant"]
    assert hist[0]["actions"] is None and hist[1]["actions"] == msg["actions"]


async def test_no_key_fallback(db, cache, market):
    msg = await handle_message(db, cache, market, "hello")
    assert msg["content"].startswith(FALLBACK_PREFIX) and "OPENROUTER_API_KEY" in msg["content"]
    assert msg["actions"] == []
    assert len(recent_messages(db, 100)) == 2


async def test_llm_error_fallback_and_real_reply(db, cache, market, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    seen = {}

    async def failing(messages):
        raise LLMError("boom")
    monkeypatch.setattr(service, "call_llm", failing)
    msg = await handle_message(db, cache, market, "hi")
    assert msg["content"].startswith(FALLBACK_PREFIX) and msg["actions"] == []

    async def ok(messages):
        seen["messages"] = messages
        return LLMReply("Placing a buy for 1 AAPL", [{"ticker": "AAPL", "side": "buy", "quantity": 1}])
    monkeypatch.setattr(service, "call_llm", ok)
    msg = await handle_message(db, cache, market, "buy one apple")
    assert msg["actions"][0]["price"] == 190.0
    roles = [m["role"] for m in seen["messages"]]
    assert roles == ["system", "system", "user", "user"]      # fallback reply left out
    assert "Cash: $10000.00" in seen["messages"][1]["content"]


async def test_portfolio_context_lists_positions(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 1, "buy")
    ctx = service.portfolio_context(db, cache)
    assert "AAPL: 1 sh" in ctx and "Watchlist:" in ctx and "NFLX: $600.00" in ctx
