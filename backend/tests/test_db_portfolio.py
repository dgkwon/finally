"""DB init/seed, Trade Rules (PLAN.md §7), valuation and snapshots."""
import pytest

from app.db import DEFAULT_WATCHLIST, Database, resolve_db_path
from app.portfolio import (TradeError, execute_trade, fmt_qty, get_history, get_portfolio,
                           record_snapshot)
from app.watchlist import NotOnWatchlistError, add_to_watchlist, remove_from_watchlist


def cash(db):
    with db.connect() as c:
        return c.execute("SELECT cash_balance FROM users_profile").fetchone()[0]


def position(db, ticker):
    with db.connect() as c:
        return c.execute("SELECT quantity, avg_cost FROM positions WHERE ticker = ?", (ticker,)).fetchone()


# ---- database ----

def test_init_seeds_once(tmp_path):
    d = Database(tmp_path / "sub" / "x.db")
    d.init()
    assert cash(d) == 10000.0
    assert d.priced_tickers() == sorted(DEFAULT_WATCHLIST)
    with d.connect() as c:
        c.execute("DELETE FROM watchlist")
        c.execute("UPDATE users_profile SET cash_balance = 5")
    d.init()   # restart: no re-seed
    assert cash(d) == 5 and d.priced_tickers() == []


def test_db_path_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "a.db"))
    assert resolve_db_path() == tmp_path / "a.db"
    monkeypatch.setenv("DB_PATH", "  ")
    assert resolve_db_path().parts[-2:] == ("db", "finally.db")


def test_all_tables_have_user_id(db):
    with db.connect() as c:
        for t in ["watchlist", "positions", "trades", "portfolio_snapshots", "chat_messages"]:
            cols = {r["name"] for r in c.execute(f"PRAGMA table_info({t})")}
            assert "user_id" in cols


# ---- trade rules ----

async def test_buy_then_weighted_avg(db, cache, market):
    t = await execute_trade(db, cache, market, " aapl ", 10, "buy")
    assert (t.ticker, t.side, t.quantity, t.price) == ("AAPL", "buy", 10.0, 190.0)
    assert cash(db) == pytest.approx(10000 - 1900)
    cache.update("AAPL", 210.0)
    await execute_trade(db, cache, market, "AAPL", 10, "buy")
    q, avg = position(db, "AAPL")
    assert q == 20 and avg == pytest.approx(200.0)


async def test_sell_at_loss_keeps_avg_and_full_sell_deletes(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 4, "buy")
    cache.update("AAPL", 180.0)
    await execute_trade(db, cache, market, "AAPL", 1, "sell")
    q, avg = position(db, "AAPL")
    assert q == 3 and avg == 190.0
    assert cash(db) == pytest.approx(10000 - 760 + 180)
    await execute_trade(db, cache, market, "AAPL", 3, "sell")
    assert position(db, "AAPL") is None
    assert "AAPL" not in market.removed   # still watched, so still priced


async def test_fractional_rounding_and_tolerance(db, cache, market):
    t = await execute_trade(db, cache, market, "AAPL", 0.123456, "buy")
    assert t.quantity == 0.1235
    for _ in range(3):
        await execute_trade(db, cache, market, "AAPL", 0.1, "buy")
    await execute_trade(db, cache, market, "AAPL", 0.4235, "sell")   # float error absorbed
    assert position(db, "AAPL") is None


@pytest.mark.parametrize("qty", [0, -1, 0.00004, float("nan"), float("inf")])
async def test_bad_quantity(db, cache, market, qty):
    with pytest.raises(TradeError, match="^Quantity must be greater than 0$"):
        await execute_trade(db, cache, market, "AAPL", qty, "buy")


async def test_error_strings_and_check_order(db, cache, market):
    with pytest.raises(TradeError, match=r"^Invalid ticker: 123$"):
        await execute_trade(db, cache, market, "123", 0, "buy")           # ticker before qty
    with pytest.raises(TradeError, match=r"^No price available for PYPL$"):
        await execute_trade(db, cache, market, "pypl", 0, "sell")         # price before qty/shares
    with pytest.raises(TradeError, match=r"^Insufficient shares: hold 0$"):
        await execute_trade(db, cache, market, "NFLX", 1, "sell")
    with pytest.raises(TradeError, match=r"^Insufficient cash: need \$12000\.00, have \$10000\.00$"):
        await execute_trade(db, cache, market, "NFLX", 20, "buy")
    await execute_trade(db, cache, market, "AAPL", 2, "buy")
    with pytest.raises(TradeError, match=r"^Insufficient shares: hold 2$"):
        await execute_trade(db, cache, market, "AAPL", 2.5, "sell")
    assert cash(db) == pytest.approx(10000 - 380)   # failures changed nothing


async def test_trades_logged_and_snapshot_recorded(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 1, "buy")
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 1
    assert len(get_history(db)) == 1


async def test_closing_unwatched_position_stops_pricing(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 1, "buy")
    await remove_from_watchlist(db, market, "AAPL")
    assert "AAPL" in cache.tickers()                 # held: still priced
    await execute_trade(db, cache, market, "AAPL", 1, "sell")
    assert "AAPL" not in cache.tickers() and market.removed == ["AAPL"]


# ---- valuation ----

async def test_portfolio_valuation(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 10, "buy")
    cache.update("AAPL", 191.24)
    p = get_portfolio(db, cache)
    assert p["cash_balance"] == pytest.approx(8100)
    assert p["positions_value"] == pytest.approx(1912.4)
    assert p["total_value"] == pytest.approx(10012.4)
    pos = p["positions"][0]
    assert pos["unrealized_pnl"] == pytest.approx(12.4)
    assert pos["unrealized_pnl_pct"] == pytest.approx(12.4 / 1900 * 100)
    assert set(pos) == {"ticker", "quantity", "avg_cost", "current_price", "market_value",
                        "unrealized_pnl", "unrealized_pnl_pct"}


async def test_unpriced_position_falls_back_to_avg_cost(db, cache, market):
    await execute_trade(db, cache, market, "AAPL", 1, "buy")
    cache.remove("AAPL")
    pos = get_portfolio(db, cache)["positions"][0]
    assert pos["current_price"] == 190.0 and pos["unrealized_pnl"] == 0


def test_snapshot_history_order(db, cache):
    record_snapshot(db, cache)
    record_snapshot(db, cache)
    h = get_history(db)
    assert len(h) == 2 and h[0]["recorded_at"] <= h[1]["recorded_at"]
    assert h[0]["total_value"] == 10000.0 and h[0]["recorded_at"].endswith("Z")


# ---- watchlist ----

async def test_watchlist_add_idempotent_and_remove(db, cache, market):
    item = await add_to_watchlist(db, cache, market, " pypl ")
    assert item["ticker"] == "PYPL" and item["price"] == 100.0 and item["change_pct"] == 0
    again = await add_to_watchlist(db, cache, market, "PYPL")
    assert again["added_at"] == item["added_at"]
    await remove_from_watchlist(db, market, "pypl")
    assert "PYPL" not in cache.tickers()
    with pytest.raises(NotOnWatchlistError, match="^PYPL is not on the watchlist$"):
        await remove_from_watchlist(db, market, "PYPL")


def test_fmt_qty():
    assert [fmt_qty(x) for x in (2, 2.5, 0.12345, 0)] == ["2", "2.5", "0.1235", "0"]
