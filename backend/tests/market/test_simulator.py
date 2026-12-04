import asyncio
import math
import random
import statistics

import pytest

from app.market import PriceCache
from app.market.simulator import (
    KNOWN_TICKERS, PRICE_FLOOR, SECTOR_LOADINGS, GBMEngine, SimulatorSource, spec_for, stable_seed_price,
)

DEFAULT = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def test_seeds():
    assert GBMEngine().add("AAPL") == 190.0
    assert stable_seed_price("XYZ") == 80.26 and stable_seed_price("ZZZZ") == 201.25
    assert all(50 <= stable_seed_price(s) <= 300 for s in ["A", "QQQQ", "BRK.A", "ZZZZZ"])
    assert all(t in KNOWN_TICKERS for t in DEFAULT)


def test_unknown_ticker_spec():
    spec = spec_for("XYZ")
    assert (spec.seed_price, spec.volatility, spec.sector) == (80.26, 0.30, "other")
    assert spec_for("AAPL") is KNOWN_TICKERS["AAPL"]


def test_sector_loadings_valid():
    for bm, bs in SECTOR_LOADINGS.values():
        assert bm * bm + bs * bs <= 1        # idiosyncratic weight stays real
    assert all(s.sector in SECTOR_LOADINGS for s in KNOWN_TICKERS.values())


def test_add_is_idempotent():
    e = GBMEngine(random.Random(0), move_fraction=1)
    e.add("AAPL")
    for _ in range(20):
        e.step()
    p = e.add("AAPL")
    assert p == e._published["AAPL"] and p != 190.0


def test_step_empty():
    assert GBMEngine().step() == {}


def test_deterministic():
    a, b = GBMEngine(random.Random(42)), GBMEngine(random.Random(42))
    for e in (a, b):
        for t in DEFAULT:
            e.add(t)
    assert [a.step() for _ in range(200)] == [b.step() for _ in range(200)]


def test_prices_valid_and_only_changes():
    e = GBMEngine(random.Random(1), event_prob=0.01)
    for t in DEFAULT + ["XYZ"]:
        e.add(t)
    last = {t: e.add(t) for t in DEFAULT + ["XYZ"]}
    for _ in range(10_000):
        for sym, p in e.step().items():
            assert p >= 1.0 and round(p, 2) == p and p != last[sym]
            last[sym] = p


def test_price_floor():
    e = GBMEngine(random.Random(9), move_fraction=0, event_prob=1)
    e.add("XYZ")
    e._price["XYZ"] = 1.01
    e._published["XYZ"] = 1.01
    for _ in range(200):
        e.step()
        assert e._price["XYZ"] >= PRICE_FLOOR


def test_move_fraction():
    e = GBMEngine(random.Random(2), event_prob=0)
    for t in DEFAULT:
        e.add(t)
    touched = 0
    for _ in range(3000):
        before = dict(e._price)
        e.step()
        touched += sum(e._price[t] != before[t] for t in DEFAULT)
    assert touched / (3000 * 10) == pytest.approx(1 / 3, abs=0.05)


def test_dt_scales_with_move_fraction():
    # A mover takes the time since its expected last move: variance per second is constant.
    assert GBMEngine(move_fraction=1 / 3).dt == pytest.approx(3 * GBMEngine(move_fraction=1).dt)


def test_gbm_math():
    e = GBMEngine(random.Random(3), move_fraction=1, event_prob=0)
    e.add("AAPL")
    spec = KNOWN_TICKERS["AAPL"]
    rets = []
    for _ in range(20_000):
        p = e._price["AAPL"]
        e.step()
        rets.append(math.log(e._price["AAPL"] / p))
    sd = spec.volatility * math.sqrt(e.dt)
    assert statistics.pstdev(rets) == pytest.approx(sd, rel=0.03)
    assert abs(statistics.fmean(rets) - (spec.drift - spec.volatility**2 / 2) * e.dt) < 4 * sd / math.sqrt(20_000)


def test_correlation():
    e = GBMEngine(random.Random(4), move_fraction=1, event_prob=0)
    for t in ("AAPL", "MSFT", "JPM"):
        e.add(t)
    r = {t: [] for t in ("AAPL", "MSFT", "JPM")}
    for _ in range(5000):
        before = dict(e._price)
        e.step()
        for t in r:
            r[t].append(math.log(e._price[t] / before[t]))
    assert statistics.correlation(r["AAPL"], r["MSFT"]) == pytest.approx(0.50, abs=0.1)
    assert statistics.correlation(r["AAPL"], r["JPM"]) == pytest.approx(0.25, abs=0.1)


def test_events():
    e = GBMEngine(random.Random(5), move_fraction=0, event_prob=1)
    e.add("AAPL")
    for _ in range(100):
        p = e._price["AAPL"]
        e.step()
        assert 0.02 <= abs(e._price["AAPL"] / p - 1) <= 0.05 + 1e-12


def test_no_moves_no_changes():
    e = GBMEngine(random.Random(8), move_fraction=0, event_prob=0)
    for t in DEFAULT:
        e.add(t)
    assert all(e.step() == {} for _ in range(100))


def test_remove_readd():
    e = GBMEngine(random.Random(6), move_fraction=1)
    e.add("AAPL")
    for _ in range(50):
        e.step()
    e.remove("AAPL")
    assert "AAPL" not in e.step()
    assert e.add("AAPL") == 190.0
    e.remove("NOPE")                     # no-op


async def test_source_seeds_ticks_and_stops():
    cache = PriceCache()
    src = SimulatorSource(cache, GBMEngine(random.Random(7), move_fraction=1), tick_seconds=0.001)
    await src.start(["AAPL", "XYZ"])
    assert cache.get("XYZ").session_open == 80.26
    ts0 = cache.get("AAPL").timestamp
    await asyncio.sleep(0.05)
    e = cache.get("AAPL")
    assert e.timestamp > ts0 and e.previous_price != e.price
    assert e.session_open == 190.0       # ticks never move the baseline
    await src.stop()
    await src.stop()


async def test_source_add_remove_readd_resets_session_open():
    cache = PriceCache()
    src = SimulatorSource(cache, GBMEngine(random.Random(10), move_fraction=1), tick_seconds=0.001)
    await src.start(["AAPL"])
    await src.add_ticker("PYPL")         # priced before add_ticker returns
    assert cache.get_price("PYPL") == 70.0 and src.tickers() == {"AAPL", "PYPL"}
    await asyncio.sleep(0.03)
    await src.remove_ticker("PYPL")
    assert cache.get("PYPL") is None and "PYPL" not in src.engine._specs
    await src.add_ticker("PYPL")
    e = cache.get("PYPL")
    assert (e.price, e.session_open, e.direction) == (70.0, 70.0, "flat")
    await src.stop()


async def test_source_survives_bad_tick(monkeypatch):
    cache = PriceCache()
    engine = GBMEngine(random.Random(11), move_fraction=1)
    src = SimulatorSource(cache, engine, tick_seconds=0.001)
    await src.start(["AAPL"])
    real_step, calls = engine.step, []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("bad tick")
        return real_step()
    monkeypatch.setattr(engine, "step", flaky)
    await asyncio.sleep(0.05)
    assert len(calls) > 1 and not src._task.done()
    await src.stop()
