import asyncio

import pytest

from app.market import MarketDataUnavailableError, UnknownTickerError
from app.services import (
    ServiceError, add_watchlist_ticker, list_watchlist, record_snapshot, remove_watchlist_ticker,
    snapshot_loop,
)
from app.services import list_history


async def test_list_default_watchlist(cache, market):
    rows = list_watchlist(cache)
    assert [r["ticker"] for r in rows] == \
        ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]
    assert set(rows[0]) == {"ticker", "price", "session_open", "change_pct", "added_at"}
    assert rows[0]["price"] == 190.0 and rows[0]["change_pct"] == 0.0


async def test_unpriced_row_has_nulls(cache, market):
    cache.remove("AAPL")
    row = list_watchlist(cache)[0]
    assert row["price"] is None and row["session_open"] is None and row["change_pct"] is None


async def test_add_prices_before_return_and_is_idempotent(cache, market):
    e = await add_watchlist_ticker(" pypl ", cache=cache, market=market)
    assert e["ticker"] == "PYPL" and e["price"] == 100.0
    again = await add_watchlist_ticker("PYPL", cache=cache, market=market)
    assert again == e
    assert [r["ticker"] for r in list_watchlist(cache)][-1] == "PYPL"
    assert len(list_watchlist(cache)) == 11


@pytest.mark.parametrize("exc,detail", [
    (UnknownTickerError("ZZZZ"), "Invalid ticker: ZZZZ"),
    (MarketDataUnavailableError("ZZZZ"), "No price available for ZZZZ"),
])
async def test_add_market_errors_are_400_and_not_stored(cache, market, exc, detail):
    market.fail["ZZZZ"] = exc
    with pytest.raises(ServiceError) as e:
        await add_watchlist_ticker("zzzz", cache=cache, market=market)
    assert (e.value.status_code, e.value.detail) == (400, detail)
    assert "ZZZZ" not in [r["ticker"] for r in list_watchlist(cache)]


async def test_add_invalid_ticker(cache, market):
    with pytest.raises(ServiceError) as e:
        await add_watchlist_ticker("not valid", cache=cache, market=market)
    assert (e.value.status_code, e.value.detail) == (400, "Invalid ticker: NOT VALID")


async def test_remove_unwatched_is_404(cache, market):
    with pytest.raises(ServiceError) as e:
        await remove_watchlist_ticker("pypl", cache=cache, market=market)
    assert (e.value.status_code, e.value.detail) == (404, "PYPL is not on the watchlist")


async def test_remove_unprices_unheld_ticker(cache, market):
    await remove_watchlist_ticker("nflx", cache=cache, market=market)
    assert "NFLX" not in cache.tickers()
    assert "NFLX" not in [r["ticker"] for r in list_watchlist(cache)]


async def test_snapshot_loop_records(cache, market):
    record_snapshot(cache)
    task = asyncio.create_task(snapshot_loop(cache, interval=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    h = list_history()
    assert len(h) >= 2 and h[0]["total_value"] == 10000.0
    assert [s["recorded_at"] for s in h] == sorted(s["recorded_at"] for s in h)
