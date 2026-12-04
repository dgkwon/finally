"""Both sources honour the MarketDataSource contract."""
import pytest

from app.market import MarketDataSource, PriceCache
from app.market.massive import MassiveSource
from app.market.simulator import SimulatorSource
from tests.market.fake_massive import FakeMassive


def make_sim(cache):
    return SimulatorSource(cache)


def make_massive(cache):
    return MassiveSource(cache, client=FakeMassive().client(), poll_seconds=3600)


@pytest.fixture(params=[make_sim, make_massive], ids=["simulator", "massive"])
async def source(request):
    cache = PriceCache()
    src: MarketDataSource = request.param(cache)
    yield src
    await src.stop()


def test_abstract_cannot_instantiate():
    with pytest.raises(TypeError):
        MarketDataSource(PriceCache())


async def test_interface(source):
    assert isinstance(source, MarketDataSource)
    await source.start(["AAPL", "MSFT"])
    assert source.tickers() == {"AAPL", "MSFT"} == source.cache.tickers()
    await source.add_ticker("NVDA")
    assert source.cache.get_price("NVDA") is not None
    source.cache.set_session_open("NVDA", 1.0)
    await source.add_ticker("NVDA")                       # idempotent: entry untouched
    assert source.cache.get("NVDA").session_open == 1.0
    await source.remove_ticker("NVDA")
    assert "NVDA" not in source.tickers() and source.cache.get("NVDA") is None
    await source.remove_ticker("NVDA")                    # no-op


async def test_stop_is_idempotent(source):
    await source.start(["AAPL"])
    await source.stop()
    await source.stop()
