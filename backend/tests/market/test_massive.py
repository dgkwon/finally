import asyncio
import logging
from datetime import date

import httpx
import pytest

from app.market import MarketDataUnavailableError, PriceCache, UnknownTickerError
from app.market import massive as massive_mod
from app.market.massive import CHUNK, EodDays, MassiveSource
from app.market.massive_api import (
    current_price, fetch_grouped_daily, fetch_snapshots, latest_session, market_today, previous_close,
    previous_weekday,
)
from tests.market.fake_massive import SNAPS, FakeMassive


class Today:
    def __init__(self, d):
        self.d = d

    def __call__(self):
        return self.d


def make(fake, today=date(2026, 11, 30), poll=3600):
    cache = PriceCache()
    return cache, MassiveSource(cache, client=fake.client(), poll_seconds=poll, today=Today(today))


def scripted_sleep(monkeypatch, delays, on_sleep):
    """Replace asyncio.sleep in massive.py: record each delay, run on_sleep, stop when it returns False."""
    real_sleep = asyncio.sleep

    async def fake_sleep(d):
        delays.append(d)
        if on_sleep() is False:
            raise asyncio.CancelledError
        await real_sleep(0)
    monkeypatch.setattr(massive_mod.asyncio, "sleep", fake_sleep)


# ---------------- massive_api helpers ----------------

def test_price_chain():
    assert current_price(SNAPS["AAPL"]) == 190.12      # lastTrade
    assert current_price(SNAPS["MSFT"]) == 421.0       # minute bar (Starter)
    assert current_price(SNAPS["NVDA"]) == 175.0       # zeros after reset -> prevDay
    assert current_price({"day": {"c": 5.0}, "prevDay": {"c": 4.0}}) == 5.0
    assert current_price({"lastTrade": {"p": "bad"}, "min": None, "prevDay": {"c": 3}}) == 3.0
    assert current_price({}) is None
    assert previous_close(SNAPS["AAPL"]) == 189.5
    assert previous_close({"prevDay": {"c": 0}}) is None and previous_close({}) is None


@pytest.mark.parametrize("d,expected", [
    (date(2026, 11, 30), date(2026, 11, 27)),   # Mon -> Fri
    (date(2026, 11, 29), date(2026, 11, 27)),   # Sun -> Fri
    (date(2026, 11, 28), date(2026, 11, 27)),   # Sat -> Fri
    (date(2026, 12, 2), date(2026, 12, 1)),     # Wed -> Tue
])
def test_previous_weekday(d, expected):
    assert previous_weekday(d) == expected


def test_market_today_is_a_date():
    assert isinstance(market_today(), date)


async def test_fetch_snapshots():
    fake = FakeMassive()
    async with fake.client() as c:
        snaps = await fetch_snapshots(c, ["AAPL", "ZZZZ"])
        assert set(snaps) == {"AAPL"}
        assert fake.requests[0].url.params["tickers"] == "AAPL,ZZZZ"
        with pytest.raises(ValueError):
            await fetch_snapshots(c, [])                  # empty would mean "whole market"
    assert len(fake.calls) == 1


async def test_fetch_grouped_daily_and_403():
    fake = FakeMassive()
    async with fake.client() as c:
        bars = await fetch_grouped_daily(c, date(2026, 11, 27))
        assert bars["AAPL"]["c"] == 190.0
        assert fake.requests[0].url.params["adjusted"] == "true"
        assert await fetch_grouped_daily(c, date(2026, 11, 26)) == {}    # holiday
        fake.fail_with = 403
        assert await fetch_grouped_daily(c, date(2026, 11, 27)) == {}    # not entitled yet
        fake.fail_with = 500
        with pytest.raises(httpx.HTTPStatusError):
            await fetch_grouped_daily(c, date(2026, 11, 27))


async def test_latest_session():
    fake = FakeMassive()
    async with fake.client() as c:
        d, bars = await latest_session(c, before=date(2026, 11, 27))   # skips 11-26 holiday
        assert d == date(2026, 11, 25) and "AAPL" in bars
        with pytest.raises(LookupError):
            await latest_session(c, before=date(2026, 1, 1), max_calls=2)


def test_eod_days_price():
    days = EodDays(date(2026, 11, 27), {"A": {"o": 9, "c": 10}, "B": {"o": 4, "c": 5}, "Z": {"c": 0}},
                   date(2026, 11, 25), {"A": {"c": 8}})
    assert days.price("A") == (10.0, 8.0)
    assert days.price("B") == (5.0, 4.0)           # not in D0 -> D1 open
    assert days.price("Z") == (None, None)         # zero close counts as missing
    assert days.price("NOPE") == (None, None)


# ---------------- snapshot mode ----------------

async def test_snapshot_mode_start_and_poll():
    fake = FakeMassive()
    cache, src = make(fake)
    assert src.mode == "unknown"
    await src.start(["AAPL", "MSFT"])
    assert src.mode == "snapshot" and len(fake.calls) == 1
    a = cache.get("AAPL")
    assert (a.price, a.session_open) == (190.12, 189.5)
    fake.snaps["AAPL"] = {**SNAPS["AAPL"], "lastTrade": {"p": 191.0}}
    ts = cache.get("MSFT").timestamp
    await src._refresh()
    assert (a.price, a.previous_price, a.direction) == (191.0, 190.12, "up")
    assert cache.get("MSFT").timestamp == ts          # unchanged price: entry untouched
    await src.stop()


async def test_session_open_rolls_over():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    fake.snaps["AAPL"] = {**SNAPS["AAPL"], "prevDay": {"c": 190.0}}
    await src._refresh()
    assert cache.get("AAPL").session_open == 190.0
    await src.stop()


async def test_add_in_snapshot_mode_fetches_once():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    await src.add_ticker("MSFT")
    assert fake.requests[-1].url.params["tickers"] == "MSFT"
    assert (cache.get_price("MSFT"), cache.get("MSFT").session_open) == (421.0, 418.0)
    n = len(fake.calls)
    await src.add_ticker("MSFT")                          # already priced: no call
    assert len(fake.calls) == n
    await src.stop()


async def test_add_unknown_and_network_errors():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    with pytest.raises(UnknownTickerError) as e:
        await src.add_ticker("ZZZZ")
    assert str(e.value) == "Invalid ticker: ZZZZ"
    assert "ZZZZ" not in src.tickers()
    for failure in ("network", 500, 429, 401, "badjson"):
        fake.fail_with = failure
        with pytest.raises(MarketDataUnavailableError) as e:
            await src.add_ticker("MSFT")
        assert str(e.value) == "No price available for MSFT"
    assert cache.get("MSFT") is None and src.tickers() == {"AAPL"}
    await src.stop()


async def test_add_in_unknown_mode_detects_first():
    fake = FakeMassive(fail_with="network")
    cache, src = make(fake)
    await src.start([])
    assert src.mode == "unknown"
    fake.fail_with = None
    await src.add_ticker("AAPL")
    assert src.mode == "snapshot" and cache.get_price("AAPL") == 190.12
    await src.stop()


async def test_chunking():
    fake = FakeMassive()
    cache, src = make(fake)
    tickers = [f"T{chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(CHUNK + 5)]
    await src.start(tickers)
    assert len(fake.calls) == 2
    assert [len(r.url.params["tickers"].split(",")) for r in fake.requests] == [CHUNK, 5]
    await src.stop()


async def test_failed_poll_keeps_cache_and_backs_off(monkeypatch):
    fake = FakeMassive()
    cache, src = make(fake, poll=10)
    await src.start(["AAPL"])
    src._task.cancel()                       # drive _run() by hand instead
    delays = []
    scripted_sleep(monkeypatch, delays, lambda: len(delays) <= 5)
    fake.fail_with = 429
    with pytest.raises(asyncio.CancelledError):
        await src._run()
    assert delays == [10, 20, 40, 80, 160, 300]
    assert cache.get_price("AAPL") == 190.12
    await src.stop()


async def test_backoff_resets_after_success(monkeypatch):
    fake = FakeMassive()
    cache, src = make(fake, poll=10)
    await src.start(["AAPL"])
    src._task.cancel()
    delays = []
    script = [429, 429, None, 500, "network"]   # failure mode for each successive poll

    def next_poll():
        if not script:
            return False
        fake.fail_with = script.pop(0)
    scripted_sleep(monkeypatch, delays, next_poll)
    with pytest.raises(asyncio.CancelledError):
        await src._run()
    assert delays == [10, 20, 40, 10, 10, 10]
    await src.stop()


async def test_403_in_snapshot_mode_does_not_demote():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    fake.snapshot_status = 403
    with pytest.raises(httpx.HTTPStatusError):
        await src._refresh()
    assert src.mode == "snapshot" and cache.get_price("AAPL") == 190.12
    await src.stop()


async def test_401_logged_once(caplog):
    fake = FakeMassive(fail_with=401)
    cache, src = make(fake)
    with caplog.at_level(logging.WARNING, logger="app.market.massive"):
        await src.start(["AAPL"])
        for _ in range(3):
            with pytest.raises(httpx.HTTPStatusError) as e:
                await src._refresh()
            src._log_failure(e.value)
    assert sum("rejected (401)" in r.message for r in caplog.records) == 1
    assert "test-key" not in caplog.text
    await src.stop()


async def test_startup_failure_then_poll_seeds():
    fake = FakeMassive(fail_with="network")
    cache, src = make(fake)
    await src.start(["AAPL"])               # must not raise
    assert src.mode == "unknown" and cache.get("AAPL") is None and src.tickers() == {"AAPL"}
    fake.fail_with = None
    await src._refresh()
    assert src.mode == "snapshot" and cache.get_price("AAPL") == 190.12
    await src.stop()


async def test_empty_set_probes_plan():
    fake = FakeMassive(snapshot_status=403)
    cache, src = make(fake)
    await src.start([])
    assert src.mode == "eod"
    assert fake.requests[0].url.params["tickers"] == "AAPL"
    await src.stop()


async def test_empty_set_in_snapshot_mode_makes_no_call():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    await src.remove_ticker("AAPL")
    n = len(fake.calls)
    await src._refresh()
    assert len(fake.calls) == n and cache.snapshot() == {}
    await src.stop()


async def test_remove_during_poll_is_not_resurrected():
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL", "MSFT"])
    await src.remove_ticker("MSFT")
    src._apply("MSFT", 500.0, 400.0)          # late result for a removed ticker
    assert cache.get("MSFT") is None
    await src.stop()


# ---------------- eod mode ----------------

async def test_eod_mode():
    fake = FakeMassive(snapshot_status=403)
    today = Today(date(2026, 11, 30))
    cache = PriceCache()
    src = MassiveSource(cache, client=fake.client(), today=today)
    await src.start(["AAPL", "MSFT"])
    assert src.mode == "eod"
    # snapshot 403, then 11-27 (found), 11-26 (holiday: empty), 11-25 (found)
    assert len(fake.calls) == 4
    a = cache.get("AAPL")
    assert (a.price, a.session_open) == (190.0, 188.0)
    n = len(fake.calls)
    await src.add_ticker("NVDA")                       # from stored day, no call
    assert len(fake.calls) == n
    assert cache.get("NVDA").session_open == 176       # not in D0 -> D1 open
    with pytest.raises(UnknownTickerError):
        await src.add_ticker("ZZZZ")
    await src._refresh()                               # same day: nothing newer, no call
    assert len(fake.calls) == n
    today.d = date(2026, 12, 1)
    await src._refresh()                               # rolls to 11-30
    assert (a.price, a.previous_price, a.session_open) == (192.0, 190.0, 190.0)
    assert cache.get("MSFT").direction == "down"
    await src.stop()


async def test_eod_not_published_yet_retries_later():
    fake = FakeMassive(snapshot_status=403)
    today = Today(date(2026, 11, 30))
    cache, src = make(fake)
    src._today = today
    await src.start(["AAPL"])
    del fake.grouped["2026-11-30"]
    today.d = date(2026, 12, 1)
    await src._refresh()                               # 11-30 empty: keep the stored day
    assert src._eod.d1 == date(2026, 11, 27) and cache.get_price("AAPL") == 190.0
    await src.stop()


async def test_eod_rate_limit_retries_after_60s(monkeypatch):
    fake = FakeMassive(snapshot_status=403)
    cache, src = make(fake, poll=10)
    await src.start(["AAPL"])
    src._task.cancel()
    src._eod = None                                    # force a refetch so the 429 is hit
    delays = []
    scripted_sleep(monkeypatch, delays, lambda: len(delays) <= 2)
    fake.fail_with = 429
    with pytest.raises(asyncio.CancelledError):
        await src._run()
    assert delays == [60, 60, 60]                      # days not loaded: never wait an hour
    await src.stop()


async def test_eod_startup_failure_retries_in_60s_not_an_hour(monkeypatch):
    # Free key: snapshot 403 -> eod, then the grouped-daily walk-back is rate-limited.
    fake = FakeMassive(snapshot_status=403, grouped_status=429)
    cache, src = make(fake, poll=10)
    await src.start(["AAPL"])                          # must not raise
    assert src.mode == "eod" and src._eod is None and cache.get("AAPL") is None
    src._task.cancel()
    delays = []

    def next_poll():
        if len(delays) == 2:
            fake.grouped_status = 200                  # rate limit lifted before the 2nd retry
        return len(delays) <= 2
    scripted_sleep(monkeypatch, delays, next_poll)
    with pytest.raises(asyncio.CancelledError):
        await src._run()
    # first retry soon; once the days load, back to the hourly refresh
    assert delays == [60, 60, 3600.0]
    assert cache.get_price("AAPL") == 190.0
    await src.stop()


async def test_eod_interval_is_hourly_once_loaded():
    fake = FakeMassive(snapshot_status=403)
    cache, src = make(fake)
    await src.start(["AAPL"])
    assert src._eod is not None and src._interval() == 3600.0
    await src.stop()


# ---------------- wrong-shaped replies ----------------

BAD_SHAPES = [
    ["unexpected"],                                    # top level is a list
    None,                                              # JSON null
    {"tickers": {"AAPL": {}}, "results": {"x": 1}},    # list field is an object
    {"tickers": 5, "results": "x"},                    # list field is a scalar
]


@pytest.mark.parametrize("body", BAD_SHAPES)
async def test_fetchers_raise_value_error_on_wrong_shape(body):
    fake = FakeMassive(fail_with=("json", body))
    async with fake.client() as c:
        with pytest.raises(ValueError):
            await fetch_snapshots(c, ["AAPL"])
        with pytest.raises(ValueError):
            await fetch_grouped_daily(c, date(2026, 11, 27))


@pytest.mark.parametrize("body", BAD_SHAPES)
async def test_add_ticker_wrong_shape_is_unavailable_not_a_crash(body):
    fake = FakeMassive()
    cache, src = make(fake)
    await src.start(["AAPL"])
    fake.fail_with = ("json", body)
    with pytest.raises(MarketDataUnavailableError):
        await src.add_ticker("MSFT")
    assert cache.get("MSFT") is None and "MSFT" not in src.tickers()
    await src.stop()


async def test_junk_items_are_skipped():
    fake = FakeMassive(fail_with=("json", {"tickers": [
        "AAPL", 7, None, {"ticker": 5}, {"no_ticker": 1},
        {"ticker": "MSFT", "lastTrade": [1], "min": "x", "day": {"c": "bad"}, "prevDay": {"c": 418.0}},
    ]}))
    async with fake.client() as c:
        snaps = await fetch_snapshots(c, ["AAPL", "MSFT"])
    assert set(snaps) == {"MSFT"}
    assert current_price(snaps["MSFT"]) == 418.0       # junk nested fields fall through the chain


def test_eod_days_price_ignores_junk():
    days = EodDays(date(2026, 11, 27), {"A": {"o": "x", "c": "10"}, "B": {"c": [1]}},
                   date(2026, 11, 25), {"A": {"c": None}})
    assert days.price("A") == (10.0, None)
    assert days.price("B") == (None, None)


async def test_eod_add_when_days_missing_refreshes():
    fake = FakeMassive(snapshot_status=403, fail_with="network")
    cache, src = make(fake)
    await src.start([])
    assert src.mode == "unknown"
    fake.fail_with = None
    await src.add_ticker("AAPL")                       # detects eod, loads days, then prices
    assert src.mode == "eod" and cache.get_price("AAPL") == 190.0
    await src.stop()
