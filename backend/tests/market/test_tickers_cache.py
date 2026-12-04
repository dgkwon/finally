import json

import pytest

from app.market import InvalidTickerError, PriceCache, PriceEntry, normalize_ticker


@pytest.mark.parametrize("raw,expected", [
    (" aapl ", "AAPL"), ("brk.b", "BRK.B"), ("V", "V"), ("googl", "GOOGL"), ("\tmsft\n", "MSFT"), ("ab.cd", "AB.CD"),
])
def test_normalize_ok(raw, expected):
    assert normalize_ticker(raw) == expected


@pytest.mark.parametrize("raw", ["", "  ", "TOOLONG", "A1", "BRK.BBB", "BRK.", ".B", "AA-B", "A B", "ÄAPL", "A..B"])
def test_normalize_rejects(raw):
    with pytest.raises(InvalidTickerError) as e:
        normalize_ticker(raw)
    assert str(e.value) == f"Invalid ticker: {raw.strip().upper()}"
    assert e.value.ticker == raw.strip().upper()


def test_invalid_ticker_is_value_error():
    assert issubclass(InvalidTickerError, ValueError)


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_cache_lifecycle():
    clock = FakeClock()
    cache = PriceCache(clock)
    e = cache.seed("AAPL", 190.0)
    assert (e.direction, e.change_pct, e.session_open, e.timestamp) == ("flat", 0.0, 190.0, 1000.0)
    clock.t = 1001.0
    assert cache.update("AAPL", 191.9)
    e = cache.get("AAPL")
    assert (e.previous_price, e.price, e.direction, e.timestamp) == (190.0, 191.9, "up", 1001.0)
    assert e.change_pct == pytest.approx(1.0)
    clock.t = 1002.0
    assert not cache.update("AAPL", 191.9)          # unchanged: nothing moves
    assert (e.direction, e.timestamp, e.previous_price) == ("up", 1001.0, 190.0)
    assert cache.update("AAPL", 191.0) and e.direction == "down"
    cache.remove("AAPL")
    assert not cache.update("AAPL", 200.0)          # late write after removal is ignored
    assert cache.get("AAPL") is None and cache.snapshot() == {}
    cache.remove("AAPL")                            # removing twice is a no-op


def test_seed_with_session_open_and_reseed_resets():
    cache = PriceCache(lambda: 1.0)
    cache.seed("AAPL", 190.0, session_open=180.0)
    assert cache.get("AAPL").change_pct == pytest.approx(5.5555, abs=1e-3)
    cache.update("AAPL", 200.0)
    e = cache.seed("AAPL", 150.0)                   # re-seed replaces the entry entirely
    assert (e.price, e.previous_price, e.session_open, e.direction) == (150.0, 150.0, 150.0, "flat")


def test_set_session_open():
    cache = PriceCache()
    cache.seed("AAPL", 100.0)
    cache.set_session_open("AAPL", 80.0)
    assert cache.get("AAPL").change_pct == pytest.approx(25.0)
    cache.set_session_open("NOPE", 1.0)             # unknown ticker: ignored
    assert cache.get("NOPE") is None


def test_reads():
    cache = PriceCache()
    assert cache.get_price("AAPL") is None and cache.tickers() == set()
    cache.seed("AAPL", 190.0)
    cache.seed("MSFT", 420.0)
    assert cache.get_price("AAPL") == 190.0
    assert cache.tickers() == {"AAPL", "MSFT"}
    t = cache.tickers()
    t.add("X")                                      # returns a copy
    assert "X" not in cache.tickers()


def test_change_pct_zero_session_open():
    assert PriceEntry("X", 10.0, 9.0, 0.0, 0.0).change_pct == 0.0


def test_snapshot_shape():
    cache = PriceCache(lambda: 1764316800.5)
    cache.seed("AAPL", 189.5)
    cache.update("AAPL", 190.12)
    item = json.loads(json.dumps(cache.snapshot()))["AAPL"]
    assert set(item) == {"ticker", "price", "previous_price", "session_open", "change_pct", "direction", "timestamp"}
    assert item["ticker"] == "AAPL" and item["timestamp"] == 1764316800.5
    assert item["direction"] == "up" and item["change_pct"] == pytest.approx(0.327, abs=1e-3)
