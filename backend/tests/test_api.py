"""HTTP routes against the real app (simulator market, temp DB): status codes and §8 shapes."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_fresh_portfolio_and_watchlist(client):
    p = client.get("/api/portfolio").json()
    assert p == {"cash_balance": 10000.0, "positions_value": 0, "total_value": 10000.0,
                 "unrealized_pnl": 0, "positions": []}
    wl = client.get("/api/watchlist").json()
    assert [w["ticker"] for w in wl][:3] == ["AAPL", "GOOGL", "MSFT"] and len(wl) == 10
    assert set(wl[0]) == {"ticker", "price", "session_open", "change_pct", "added_at"}
    assert wl[0]["price"] > 0
    assert len(client.get("/api/portfolio/history").json()) >= 1   # startup snapshot


def test_trade_flow(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 2, "side": "buy"})
    assert r.status_code == 200
    body = r.json()
    assert set(body["trade"]) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert body["trade"]["ticker"] == "AAPL" and body["portfolio"]["positions"][0]["quantity"] == 2
    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 2, "side": "sell"})
    assert r.status_code == 200 and r.json()["portfolio"]["positions"] == []


@pytest.mark.parametrize("payload,status,detail", [
    ({"ticker": "AAPL", "quantity": 0, "side": "buy"}, 400, "Quantity must be greater than 0"),
    ({"ticker": "!!", "quantity": 1, "side": "buy"}, 400, "Invalid ticker: !!"),
    ({"ticker": "PYPL", "quantity": 1, "side": "buy"}, 400, "No price available for PYPL"),
    ({"ticker": "AAPL", "quantity": 1, "side": "sell"}, 400, "Insufficient shares: hold 0"),
    ({"ticker": "AAPL", "quantity": 1, "side": "hold"}, 422, None),
    ({"ticker": "AAPL", "quantity": "many", "side": "buy"}, 422, None),
])
def test_trade_errors(client, payload, status, detail):
    r = client.post("/api/portfolio/trade", json=payload)
    assert r.status_code == status
    if detail:
        assert r.json() == {"detail": detail}


def test_watchlist_crud(client):
    r = client.post("/api/watchlist", json={"ticker": "pypl"})
    assert r.status_code == 200 and r.json()["ticker"] == "PYPL" and r.json()["price"] > 0
    assert client.post("/api/watchlist", json={"ticker": "PYPL"}).status_code == 200
    assert [w["ticker"] for w in client.get("/api/watchlist").json()][-1] == "PYPL"
    assert client.post("/api/watchlist", json={"ticker": "bad!"}).status_code == 400
    assert client.delete("/api/watchlist/pypl").status_code == 204
    r = client.delete("/api/watchlist/PYPL")
    assert r.status_code == 404 and r.json() == {"detail": "PYPL is not on the watchlist"}


def test_chat_and_history(client):
    r = client.post("/api/chat", json={"message": "buy 1 AAPL"})
    assert r.status_code == 200
    msg = r.json()
    assert set(msg) == {"id", "role", "content", "actions", "created_at"}
    assert msg["actions"][0]["status"] == "executed"
    r = client.post("/api/chat", json={"message": "sell 1 NFLX"}).json()
    assert r["actions"][0]["error"] == "Insufficient shares: hold 0"
    hist = client.get("/api/chat/history").json()
    assert [m["role"] for m in hist] == ["user", "assistant", "user", "assistant"]


def test_stream_route_registered(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/api/stream/prices", "/api/portfolio", "/api/chat/history"} <= set(paths)
