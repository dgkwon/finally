"""Chat flow against the real services and a temp DB, with the LLM always faked."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, services
from app.chat import AI_UNAVAILABLE_MESSAGE, chat_history, handle_chat, llm, router
from app.chat.schema import ChatPlan, TradeRequest, WatchlistRequest
from app.chat.service import execute_plan
from tests.conftest import FakeMarket


def _llm_reply(payload) -> SimpleNamespace:
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def real_llm(monkeypatch):
    """LLM mode (not mock) with a fake key and a recording fake acompletion."""
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls: list[dict] = []
    state = SimpleNamespace(reply={"message": "ok", "trades": [], "watchlist_changes": []}, exc=None,
                            calls=calls)

    async def fake(**kwargs):
        calls.append(kwargs)
        if state.exc:
            raise state.exc
        return _llm_reply(state.reply)
    monkeypatch.setattr(llm, "_acompletion", fake)
    return state


@pytest.fixture
def mock_mode(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")

    async def boom(**kwargs):
        raise AssertionError("LLM must not be called in mock mode")
    monkeypatch.setattr(llm, "_acompletion", boom)


# ---------- action execution ----------

async def test_watchlist_runs_before_trades_and_failures_are_independent(cache, market):
    plan = ChatPlan("m", trades=[
        TradeRequest("PYPL", "buy", 2),          # priced only thanks to the add below
        TradeRequest("TSLA", "sell", 3),         # not held -> fails
        TradeRequest("aapl", "buy", 1),          # still runs after the failure
        TradeRequest("NVDA", "buy", 1000),       # insufficient cash
        TradeRequest("TOOLONGX", "buy", 1),      # invalid ticker
        TradeRequest("MSFT", "buy", 0),          # bad quantity
    ], watchlist_changes=[
        WatchlistRequest("pypl", "add"),
        WatchlistRequest("ZZZ", "remove"),       # not watched -> fails
        WatchlistRequest("bad!", "add"),         # invalid
    ])
    actions = await execute_plan(plan, cache=cache, market=market)

    assert [a["type"] for a in actions] == ["watchlist"] * 3 + ["trade"] * 6
    assert actions[0] == {"type": "watchlist", "ticker": "PYPL", "action": "add", "status": "executed"}
    assert actions[1] == {"type": "watchlist", "ticker": "ZZZ", "action": "remove", "status": "failed",
                          "error": "ZZZ is not on the watchlist"}
    assert actions[2]["status"] == "failed" and actions[2]["error"] == "Invalid ticker: BAD!"
    assert actions[3] == {"type": "trade", "ticker": "PYPL", "side": "buy", "quantity": 2.0,
                          "status": "executed", "price": 100.0}
    assert actions[4] == {"type": "trade", "ticker": "TSLA", "side": "sell", "quantity": 3,
                          "status": "failed", "error": "Insufficient shares: hold 0"}
    assert actions[5]["status"] == "executed" and actions[5]["ticker"] == "AAPL"
    assert actions[5]["price"] == 190.0
    assert actions[6]["status"] == "failed" and actions[6]["error"].startswith("Insufficient cash: need $800000.00")
    assert actions[7] == {"type": "trade", "ticker": "TOOLONGX", "side": "buy", "quantity": 1,
                          "status": "failed", "error": "Invalid ticker: TOOLONGX"}
    assert actions[8]["error"] == "Quantity must be greater than 0"
    for a in actions:
        assert ("error" in a) == (a["status"] == "failed")
        assert ("price" in a) == (a["type"] == "trade" and a["status"] == "executed")

    pf = services.get_portfolio(cache)
    assert {p["ticker"]: p["quantity"] for p in pf["positions"]} == {"AAPL": 1.0, "PYPL": 2.0}
    assert pf["cash_balance"] == pytest.approx(10000 - 200 - 190)


async def test_unexpected_exception_is_a_failed_action(cache, market, monkeypatch):
    async def explode(*a, **k):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(services, "execute_trade", explode)
    actions = await execute_plan(ChatPlan("m", trades=[TradeRequest("AAPL", "buy", 1),
                                                       TradeRequest("MSFT", "buy", 1)]),
                                 cache=cache, market=market)
    assert [a["status"] for a in actions] == ["failed", "failed"]
    assert actions[0]["error"] == "Unexpected error"


# ---------- mock mode end to end ----------

async def test_mock_buy_then_sell_unheld(cache, market, mock_mode):
    reply = await handle_chat("buy 1 AAPL", cache=cache, market=market)
    assert reply["role"] == "assistant" and reply["content"] == "Mock: buying 1 AAPL"
    assert set(reply) == {"id", "role", "content", "actions", "created_at"}
    assert reply["actions"] == [{"type": "trade", "ticker": "AAPL", "side": "buy", "quantity": 1.0,
                                 "status": "executed", "price": 190.0}]

    reply = await handle_chat("sell 1 NFLX", cache=cache, market=market)
    assert reply["actions"][0]["status"] == "failed"
    assert reply["actions"][0]["error"] == "Insufficient shares: hold 0"


async def test_mock_no_match_has_no_actions(cache, market, mock_mode):
    reply = await handle_chat("please don't buy 5 AAPL", cache=cache, market=market)
    assert reply["actions"] == []
    assert services.get_portfolio(cache)["positions"] == []


async def test_mock_add_and_remove_watchlist(cache, market, mock_mode):
    r = await handle_chat("add pypl", cache=cache, market=market)
    assert r["actions"] == [{"type": "watchlist", "ticker": "PYPL", "action": "add", "status": "executed"}]
    assert "PYPL" in [w["ticker"] for w in services.list_watchlist(cache)]
    r = await handle_chat("remove PYPL", cache=cache, market=market)
    assert r["actions"][0]["status"] == "executed"
    r = await handle_chat("remove PYPL", cache=cache, market=market)
    assert r["actions"][0] == {"type": "watchlist", "ticker": "PYPL", "action": "remove",
                               "status": "failed", "error": "PYPL is not on the watchlist"}


async def test_messages_are_stored(cache, market, mock_mode):
    await handle_chat("buy 1 AAPL", cache=cache, market=market)
    await handle_chat("hello", cache=cache, market=market)
    hist = chat_history()
    assert [(m["role"], m["content"]) for m in hist] == [
        ("user", "buy 1 AAPL"), ("assistant", "Mock: buying 1 AAPL"),
        ("user", "hello"), ("assistant", "Mock response: I'm FinAlly, your AI trading assistant."),
    ]
    assert hist[0]["actions"] is None
    assert hist[1]["actions"][0]["status"] == "executed"
    assert hist[3]["actions"] == []


# ---------- real-LLM path (faked) ----------

async def test_llm_call_shape_and_execution(cache, market, real_llm):
    real_llm.reply = {"message": "Adding PYPL and placing a buy for 3 PYPL",
                      "trades": [{"ticker": "PYPL", "side": "buy", "quantity": 3}],
                      "watchlist_changes": [{"ticker": "PYPL", "action": "add"}]}
    reply = await handle_chat("buy 3 paypal", cache=cache, market=market)

    assert [a["status"] for a in reply["actions"]] == ["executed", "executed"]
    call = real_llm.calls[0]
    assert call["model"] == "openrouter/openai/gpt-oss-120b"
    assert call["timeout"] == 30
    assert call["extra_body"] == {"provider": {"order": ["cerebras"]}}
    assert call["response_format"]["type"] == "json_schema"
    assert call["response_format"]["json_schema"]["strict"] is True
    assert call["messages"][0]["role"] == "system"
    assert call["messages"][-1] == {"role": "user", "content": "buy 3 paypal"}


async def test_llm_history_is_last_20_with_summaries_and_no_fallbacks(cache, market, real_llm):
    conn = db.connect()
    try:
        for i in range(15):
            db.insert_chat_message(conn, "user", f"q{i}", None)
            db.insert_chat_message(conn, "assistant", f"a{i}", [])
        db.insert_chat_message(conn, "user", "trade please", None)
        db.insert_chat_message(conn, "assistant", "Placing a sell for 3 TSLA", [
            {"type": "trade", "ticker": "TSLA", "side": "sell", "quantity": 3, "status": "failed",
             "error": "Insufficient shares: hold 0"}])
        db.insert_chat_message(conn, "user", "you there?", None)
        db.insert_chat_message(conn, "assistant", AI_UNAVAILABLE_MESSAGE, [])
    finally:
        conn.close()

    await handle_chat("now", cache=cache, market=market)
    msgs = real_llm.calls[0]["messages"]
    convo = msgs[2:-1]
    # 34 stored rows; the last 20 are q7..a14 (16) + 4 more, minus the fallback reply.
    assert len(convo) == 19
    assert convo[0] == {"role": "user", "content": "q7"}
    assert all(not m["content"].startswith("AI assistant unavailable") for m in convo)
    assert convo[-1] == {"role": "user", "content": "you there?"}
    assert convo[-2]["content"].endswith("[actions: sell 3 TSLA failed: Insufficient shares: hold 0]")
    assert '"cash_balance": 10000.0' in msgs[1]["content"]


@pytest.mark.parametrize("exc, reply", [
    (RuntimeError("401 Unauthorized"), None),
    (asyncio.TimeoutError(), None),
    (None, "this is not json"),
    (None, {"trades": []}),
])
async def test_llm_failure_returns_fallback(cache, market, real_llm, exc, reply):
    real_llm.exc = exc
    if reply is not None:
        real_llm.reply = reply
    r = await handle_chat("hi", cache=cache, market=market)
    assert r["content"] == AI_UNAVAILABLE_MESSAGE and r["actions"] == []
    hist = chat_history()
    assert [(m["role"], m["content"]) for m in hist] == [("user", "hi"), ("assistant", AI_UNAVAILABLE_MESSAGE)]


async def test_missing_key_falls_back_without_calling(cache, market, real_llm, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    r = await handle_chat("hi", cache=cache, market=market)
    assert r["content"] == AI_UNAVAILABLE_MESSAGE
    assert real_llm.calls == []


# ---------- router ----------

@pytest.fixture
def api(cache, mock_mode):
    app = FastAPI()
    app.include_router(router)
    app.state.cache = cache
    app.state.market = FakeMarket(cache)
    with TestClient(app) as c:
        c.portal.call(app.state.market.start, db.DEFAULT_WATCHLIST)
        yield c


def test_router_chat_and_history(api):
    r = api.post("/api/chat", json={"message": "buy 2 MSFT"})
    assert r.status_code == 200
    body = r.json()
    assert body["actions"][0]["status"] == "executed" and body["actions"][0]["price"] == 420.0
    assert body["created_at"].endswith("Z")

    h = api.get("/api/chat/history")
    assert h.status_code == 200
    assert [m["role"] for m in h.json()] == ["user", "assistant"]
    assert h.json()[0]["actions"] is None
    assert h.json()[1] == body


def test_router_history_limit_100(api):
    conn = db.connect()
    try:
        for i in range(120):
            db.insert_chat_message(conn, "user", f"m{i}", None)
    finally:
        conn.close()
    h = api.get("/api/chat/history").json()
    assert len(h) == 100 and h[0]["content"] == "m20" and h[-1]["content"] == "m119"


def test_router_rejects_bad_body(api):
    assert api.post("/api/chat", json={}).status_code == 422
    assert api.post("/api/chat", json={"message": 5}).status_code == 422
