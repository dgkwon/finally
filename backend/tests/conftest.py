"""Shared fixtures: a temporary DB per test, a deterministic fake market, and an API client."""
from collections.abc import Iterable

import pytest
from fastapi.testclient import TestClient

from app import db
from app.market import MarketDataSource, PriceCache

# Fixed prices so trade maths is exact. Unknown tickers get DEFAULT_PRICE.
PRICES = {
    "AAPL": 190.0, "GOOGL": 175.0, "MSFT": 420.0, "AMZN": 185.0, "TSLA": 250.0,
    "NVDA": 800.0, "META": 500.0, "JPM": 200.0, "V": 280.0, "NFLX": 600.0,
}
DEFAULT_PRICE = 100.0


class FakeMarket(MarketDataSource):
    """A MarketDataSource that never moves prices. `fail` maps ticker -> exception
    for add_ticker to raise (to imitate Massive errors)."""

    def __init__(self, cache: PriceCache, prices: dict[str, float] | None = None) -> None:
        super().__init__(cache)
        self.prices = dict(PRICES if prices is None else prices)
        self.fail: dict[str, Exception] = {}
        self.started = False
        self.removed: list[str] = []

    async def start(self, tickers: Iterable[str]) -> None:
        for t in tickers:
            await self.add_ticker(t)
        self.started = True

    async def stop(self) -> None:
        self.started = False

    async def add_ticker(self, ticker: str) -> None:
        if ticker in self.fail:
            raise self.fail[ticker]
        if self.cache.get(ticker) is None:
            self.cache.seed(ticker, self.prices.get(ticker, DEFAULT_PRICE))

    async def remove_ticker(self, ticker: str) -> None:
        self.removed.append(ticker)
        self.cache.remove(ticker)

    def set_price(self, ticker: str, price: float) -> None:
        self.cache.update(ticker, price)


@pytest.fixture(autouse=True)
def db_path(tmp_path, monkeypatch):
    """Every test gets its own seeded SQLite file; the real db/finally.db is never touched."""
    path = tmp_path / "finally.db"
    monkeypatch.setenv("DB_PATH", str(path))
    db.init_db()
    return path


@pytest.fixture
def cache() -> PriceCache:
    return PriceCache()


@pytest.fixture
async def market(cache) -> FakeMarket:
    """A started fake market pricing the default watchlist."""
    m = FakeMarket(cache)
    await m.start(db.DEFAULT_WATCHLIST)
    return m


@pytest.fixture
def client(monkeypatch):
    """TestClient on the real app (full lifespan) with the fake market swapped in."""
    import app.main as main

    made: list[FakeMarket] = []

    def factory(cache):
        made.append(FakeMarket(cache))
        return made[-1]
    monkeypatch.setattr(main, "create_market_source", factory)

    async def no_preload():                           # never import litellm in API tests
        return None
    monkeypatch.setattr(main, "preload_llm", no_preload)
    with TestClient(main.app) as c:
        c.market = made[0]
        yield c
