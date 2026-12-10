import pytest

PORTFOLIO_KEYS = {"cash_balance", "positions_value", "total_value", "unrealized_pnl", "positions"}
POSITION_KEYS = {"ticker", "quantity", "avg_cost", "current_price", "market_value",
                 "unrealized_pnl", "unrealized_pnl_pct"}
ENTRY_KEYS = {"ticker", "price", "session_open", "change_pct", "added_at"}


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_startup_seeds_market_and_first_snapshot(client):
    assert len(client.market.cache.tickers()) == 10
    h = client.get("/api/portfolio/history").json()
    assert len(h) == 1 and h[0]["total_value"] == 10000.0


def test_portfolio_shape(client):
    r = client.get("/api/portfolio")
    assert r.status_code == 200 and set(r.json()) == PORTFOLIO_KEYS
    assert r.json()["cash_balance"] == 10000.0 and r.json()["positions"] == []


def test_buy_and_sell(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 10, "side": "buy"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"trade", "portfolio"}
    assert set(body["trade"]) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert body["trade"]["ticker"] == "AAPL" and body["trade"]["price"] == 190.0
    p = body["portfolio"]
    assert set(p) == PORTFOLIO_KEYS and set(p["positions"][0]) == POSITION_KEYS
    assert p["cash_balance"] == pytest.approx(8100.0)

    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 10, "side": "sell"})
    assert r.status_code == 200 and r.json()["portfolio"]["positions"] == []
    assert len(client.get("/api/portfolio/history").json()) == 3


@pytest.mark.parametrize("body,detail", [
    ({"ticker": "123", "quantity": 1, "side": "buy"}, "Invalid ticker: 123"),
    ({"ticker": "PYPL", "quantity": 1, "side": "buy"}, "No price available for PYPL"),
    ({"ticker": "AAPL", "quantity": 0, "side": "buy"}, "Quantity must be greater than 0"),
    ({"ticker": "AAPL", "quantity": 100, "side": "buy"},
     "Insufficient cash: need $19000.00, have $10000.00"),
    ({"ticker": "NFLX", "quantity": 1, "side": "sell"}, "Insufficient shares: hold 0"),
])
def test_trade_business_errors_are_400(client, body, detail):
    r = client.post("/api/portfolio/trade", json=body)
    assert r.status_code == 400 and r.json() == {"detail": detail}


@pytest.mark.parametrize("body", [
    {"ticker": "AAPL", "quantity": "lots", "side": "buy"},
    {"ticker": "AAPL", "quantity": 1, "side": "hold"},
    {"ticker": "AAPL", "side": "buy"},
])
def test_trade_schema_errors_are_422(client, body):
    assert client.post("/api/portfolio/trade", json=body).status_code == 422


def test_watchlist_crud(client):
    rows = client.get("/api/watchlist").json()
    assert len(rows) == 10 and all(set(r) == ENTRY_KEYS for r in rows)

    r = client.post("/api/watchlist", json={"ticker": " pypl "})
    assert r.status_code == 200 and set(r.json()) == ENTRY_KEYS
    assert r.json()["ticker"] == "PYPL" and r.json()["price"] == 100.0
    assert client.post("/api/watchlist", json={"ticker": "PYPL"}).json() == r.json()
    assert client.get("/api/watchlist").json()[-1]["ticker"] == "PYPL"

    r = client.delete("/api/watchlist/pypl")
    assert r.status_code == 204 and r.content == b""
    assert "PYPL" not in client.market.cache.tickers()
    r = client.delete("/api/watchlist/PYPL")
    assert r.status_code == 404 and r.json() == {"detail": "PYPL is not on the watchlist"}


def test_watchlist_add_errors(client):
    r = client.post("/api/watchlist", json={"ticker": "bad ticker"})
    assert r.status_code == 400 and r.json() == {"detail": "Invalid ticker: BAD TICKER"}
    assert client.post("/api/watchlist", json={}).status_code == 422


def test_held_ticker_stays_priced_after_unwatch(client):
    client.post("/api/portfolio/trade", json={"ticker": "TSLA", "quantity": 1, "side": "buy"})
    assert client.delete("/api/watchlist/TSLA").status_code == 204
    assert "TSLA" in client.market.cache.tickers()
    p = client.get("/api/portfolio").json()
    assert p["positions"][0]["current_price"] == 250.0


def test_restart_reprices_held_unwatched_ticker(client, monkeypatch):
    """Startup prices watchlist ∪ positions."""
    import app.main as main
    from fastapi.testclient import TestClient

    client.post("/api/watchlist", json={"ticker": "PYPL"})
    client.post("/api/portfolio/trade", json={"ticker": "PYPL", "quantity": 1, "side": "buy"})
    client.delete("/api/watchlist/PYPL")
    with TestClient(main.app):                        # second lifespan run (fresh fake market)
        assert "PYPL" in main.app.state.cache.tickers()
