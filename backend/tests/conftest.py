"""Shared fixtures: a fresh seeded DB, a hand-driven price cache and a fake market source."""
from collections.abc import Iterable

import pytest

from app.db import Database
from app.market import MarketDataSource, PriceCache, UnknownTickerError


class FakeMarket(MarketDataSource):
    """Seeds fixed prices; tests move prices with cache.update(). `unknown` mimics Massive
    rejecting a symbol."""

    def __init__(self, cache: PriceCache, prices: dict[str, float] | None = None,
                 unknown: Iterable[str] = ()) -> None:
        super().__init__(cache)
        self.prices = prices or {}
        self.unknown = set(unknown)
        self.removed: list[str] = []

    async def start(self, tickers: Iterable[str]) -> None:
        for t in tickers:
            await self.add_ticker(t)

    async def stop(self) -> None:
        pass

    async def add_ticker(self, ticker: str) -> None:
        if ticker in self.unknown:
            raise UnknownTickerError(ticker)
        if self.cache.get(ticker) is None:
            self.cache.seed(ticker, self.prices.get(ticker, 100.0))

    async def remove_ticker(self, ticker: str) -> None:
        self.removed.append(ticker)
        self.cache.remove(ticker)


@pytest.fixture
def db(tmp_path) -> Database:
    d = Database(tmp_path / "test.db")
    d.init()
    return d


@pytest.fixture
def cache() -> PriceCache:
    return PriceCache()


@pytest.fixture
async def market(db, cache) -> FakeMarket:
    m = FakeMarket(cache, {"AAPL": 190.0, "NFLX": 600.0, "TSLA": 250.0})
    await m.start(db.priced_tickers())
    return m


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Tests never hit Massive or OpenRouter, whatever the developer's .env says."""
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MOCK", "false")
