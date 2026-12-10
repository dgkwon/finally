from contextlib import closing

import pytest

from app import db
from app.services import (
    ServiceError, add_watchlist_ticker, execute_trade, get_portfolio, list_history,
    remove_watchlist_ticker,
)


async def trade(t, q, side, cache, market):
    return await execute_trade(t, q, side, cache=cache, market=market)


async def err(t, q, side, cache, market) -> ServiceError:
    with pytest.raises(ServiceError) as e:
        await trade(t, q, side, cache, market)
    assert e.value.status_code == 400
    return e.value


def cash() -> float:
    with closing(db.connect()) as conn:
        return db.get_cash(conn)


def position(t):
    with closing(db.connect()) as conn:
        return db.get_position(conn, t)


async def test_fresh_portfolio(cache, market):
    p = get_portfolio(cache)
    assert p == {"cash_balance": 10000.0, "positions_value": 0, "total_value": 10000.0,
                 "unrealized_pnl": 0, "positions": []}


async def test_buy_updates_cash_position_and_log(cache, market):
    t = await trade(" aapl ", 10, "buy", cache, market)
    assert set(t) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert (t["ticker"], t["side"], t["quantity"], t["price"]) == ("AAPL", "buy", 10.0, 190.0)
    assert t["executed_at"].endswith("Z")
    assert cash() == pytest.approx(10000 - 1900)
    assert position("AAPL")["quantity"] == 10 and position("AAPL")["avg_cost"] == 190.0


async def test_weighted_average_cost_and_pnl(cache, market):
    await trade("AAPL", 10, "buy", cache, market)
    market.set_price("AAPL", 210.0)
    await trade("AAPL", 10, "buy", cache, market)
    assert position("AAPL")["avg_cost"] == pytest.approx(200.0)
    market.set_price("AAPL", 220.0)
    p = get_portfolio(cache)
    pos = p["positions"][0]
    assert pos == {
        "ticker": "AAPL", "quantity": 20.0, "avg_cost": pytest.approx(200.0),
        "current_price": 220.0, "market_value": pytest.approx(4400.0),
        "unrealized_pnl": pytest.approx(400.0), "unrealized_pnl_pct": pytest.approx(10.0),
    }
    assert p["cash_balance"] == pytest.approx(10000 - 1900 - 2100)
    assert p["positions_value"] == pytest.approx(4400.0)
    assert p["total_value"] == pytest.approx(p["cash_balance"] + 4400.0)
    assert p["unrealized_pnl"] == pytest.approx(400.0)


async def test_sell_at_loss_keeps_avg_cost(cache, market):
    await trade("TSLA", 4, "buy", cache, market)
    market.set_price("TSLA", 200.0)
    await trade("TSLA", 1, "sell", cache, market)
    assert position("TSLA")["quantity"] == 3 and position("TSLA")["avg_cost"] == 250.0
    assert cash() == pytest.approx(10000 - 1000 + 200)
    assert get_portfolio(cache)["positions"][0]["unrealized_pnl"] == pytest.approx(-150.0)


async def test_full_sell_deletes_row_and_buy_starts_fresh(cache, market):
    await trade("AAPL", 2, "buy", cache, market)
    await trade("AAPL", 2, "sell", cache, market)
    assert position("AAPL") is None
    assert "AAPL" in cache.tickers()                  # still watched -> still priced
    market.set_price("AAPL", 100.0)
    await trade("AAPL", 1, "buy", cache, market)
    assert position("AAPL")["avg_cost"] == 100.0


async def test_fractional_sell_tolerance_clamps_to_zero(cache, market):
    for _ in range(3):
        await trade("AAPL", 0.1, "buy", cache, market)   # 0.30000000000000004
    await trade("AAPL", 0.3, "sell", cache, market)
    assert position("AAPL") is None


async def test_quantity_rounded_to_4dp(cache, market):
    t = await trade("AAPL", 1.234567, "buy", cache, market)
    assert t["quantity"] == 1.2346
    assert (await err("AAPL", 0.00004, "buy", cache, market)).detail == \
        "Quantity must be greater than 0"


@pytest.mark.parametrize("q", [0, -1, float("nan"), float("inf")])
async def test_bad_quantity(cache, market, q):
    assert (await err("AAPL", q, "buy", cache, market)).detail == "Quantity must be greater than 0"


async def test_insufficient_cash_message(cache, market):
    e = await err("NVDA", 13, "buy", cache, market)    # 13 * 800 = 10400
    assert e.detail == "Insufficient cash: need $10400.00, have $10000.00"
    assert cash() == 10000.0 and position("NVDA") is None


async def test_buy_exactly_all_cash(cache, market):
    await trade("JPM", 50, "buy", cache, market)      # 50 * 200 == 10000: allowed (cash >= cost)
    assert cash() == 0.0
    e = await err("V", 1, "buy", cache, market)
    assert e.detail == "Insufficient cash: need $280.00, have $0.00"


async def test_insufficient_shares_message(cache, market):
    await trade("AAPL", 2, "buy", cache, market)
    assert (await err("AAPL", 3, "sell", cache, market)).detail == "Insufficient shares: hold 2"
    await trade("MSFT", 0.5, "buy", cache, market)
    assert (await err("MSFT", 1, "sell", cache, market)).detail == "Insufficient shares: hold 0.5"
    assert (await err("NFLX", 1, "sell", cache, market)).detail == "Insufficient shares: hold 0"


async def test_invalid_ticker(cache, market):
    assert (await err("bad1", 1, "buy", cache, market)).detail == "Invalid ticker: BAD1"
    assert (await err(" toolong ", 1, "buy", cache, market)).detail == "Invalid ticker: TOOLONG"


async def test_unpriced_ticker(cache, market):
    assert (await err("PYPL", 1, "buy", cache, market)).detail == "No price available for PYPL"


async def test_check_order(cache, market):
    # invalid ticker wins over bad quantity; no price wins over quantity and shares
    assert (await err("123", -1, "sell", cache, market)).detail == "Invalid ticker: 123"
    assert (await err("PYPL", -1, "sell", cache, market)).detail == "No price available for PYPL"
    assert (await err("AAPL", 0, "sell", cache, market)).detail == "Quantity must be greater than 0"


async def test_snapshot_after_each_trade(cache, market):
    await trade("AAPL", 1, "buy", cache, market)
    await trade("AAPL", 1, "sell", cache, market)
    h = list_history()
    assert len(h) == 2 and all(set(s) == {"total_value", "recorded_at"} for s in h)
    assert h[0]["total_value"] == pytest.approx(10000.0)


async def test_failed_trade_records_nothing(cache, market):
    await err("NFLX", 1, "sell", cache, market)
    assert list_history() == []


async def test_closing_unwatched_position_unprices_it(cache, market):
    await add_watchlist_ticker("PYPL", cache=cache, market=market)
    await trade("PYPL", 2, "buy", cache, market)
    await remove_watchlist_ticker("PYPL", cache=cache, market=market)
    assert "PYPL" in cache.tickers()                  # held -> still priced
    await trade("PYPL", 1, "sell", cache, market)
    assert "PYPL" in cache.tickers()
    await trade("PYPL", 1, "sell", cache, market)
    assert "PYPL" not in cache.tickers() and market.removed == ["PYPL"]


async def test_unpriced_position_falls_back_to_avg_cost(cache, market):
    await trade("AAPL", 1, "buy", cache, market)
    cache.remove("AAPL")
    pos = get_portfolio(cache)["positions"][0]
    assert pos["current_price"] == 190.0 and pos["unrealized_pnl"] == 0
