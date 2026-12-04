import json

import pytest

from app.market import PriceCache, create_market_source
from app.market.massive import MassiveSource
from app.market.simulator import SimulatorSource
from app.market.stream import RETRY_MS, price_events


async def test_stream_frames():
    cache = PriceCache()
    cache.seed("AAPL", 190.0)
    calls = 0

    async def disconnected():
        nonlocal calls
        calls += 1
        return calls > 2
    frames = [f async for f in price_events(cache, disconnected, interval=0)]
    assert frames[0] == f"retry: {RETRY_MS}\n\n" and len(frames) == 3
    assert frames[1].startswith("data: ") and frames[1].endswith("\n\n")
    assert "\nevent:" not in frames[1]                   # unnamed event
    assert json.loads(frames[1][6:])["AAPL"]["price"] == 190.0


async def test_stream_reflects_cache_changes_and_empty():
    cache = PriceCache()
    seen = []

    async def disconnected():
        return len(seen) >= 2
    gen = price_events(cache, disconnected, interval=0)
    assert (await anext(gen)).startswith("retry:")
    seen.append(json.loads((await anext(gen))[6:]))
    cache.seed("MSFT", 420.0)
    seen.append(json.loads((await anext(gen))[6:]))
    assert seen == [{}, {"MSFT": cache.get("MSFT").to_dict()}]
    with pytest.raises(StopAsyncIteration):
        await anext(gen)


def test_stream_route_registered():
    from fastapi import FastAPI

    from app.market import stream_router
    app = FastAPI()
    app.include_router(stream_router)
    assert app.url_path_for("stream_prices") == "/api/stream/prices"


async def test_factory(monkeypatch):
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    assert isinstance(create_market_source(PriceCache()), SimulatorSource)
    monkeypatch.setenv("MASSIVE_API_KEY", "  ")
    assert isinstance(create_market_source(PriceCache()), SimulatorSource)
    monkeypatch.setenv("MASSIVE_API_KEY", "k")
    monkeypatch.setenv("MASSIVE_POLL_SECONDS", "0.1")
    src = create_market_source(PriceCache())
    assert isinstance(src, MassiveSource) and src._poll == 2.0
    await src.stop()


@pytest.mark.parametrize("value,expected", [(None, 15.0), ("", 15.0), ("abc", 15.0), ("30", 30.0)])
async def test_factory_poll_seconds(monkeypatch, value, expected):
    monkeypatch.setenv("MASSIVE_API_KEY", "k")
    if value is None:
        monkeypatch.delenv("MASSIVE_POLL_SECONDS", raising=False)
    else:
        monkeypatch.setenv("MASSIVE_POLL_SECONDS", value)
    src = create_market_source(PriceCache())
    assert src._poll == expected
    await src.stop()
