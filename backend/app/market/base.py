"""The abstract market data source and the errors callers may see."""
from abc import ABC, abstractmethod
from collections.abc import Iterable

from .cache import PriceCache


class UnknownTickerError(Exception):
    """The source answered and does not recognise a well-formed ticker.
    Routes map it to 400 'Invalid ticker: XYZ'. Only Massive raises it."""

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker
        super().__init__(f"Invalid ticker: {ticker}")


class MarketDataUnavailableError(Exception):
    """The source could not be reached to price a ticker (network error, 5xx, 429, 401).
    Not a verdict on the ticker. Routes map it to 400 'No price available for XYZ'."""

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker
        super().__init__(f"No price available for {ticker}")


class MarketDataSource(ABC):
    """Simulator and Massive both implement this; nothing else knows which one runs."""

    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache

    @abstractmethod
    async def start(self, tickers: Iterable[str]) -> None:
        """Seed every ticker into the cache, then start the background update task.
        Returns once seeding is done; the task runs until stop(). Must not raise for a
        network problem: log it and leave those tickers to be priced by a later poll."""

    @abstractmethod
    async def stop(self) -> None:
        """Cancel the background task and release resources. Idempotent."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> None:
        """Add a normalised ticker to the priced set. On return it has a price in the cache.
        Idempotent: an already-priced ticker is left untouched (session_open kept).
        Raises UnknownTickerError or MarketDataUnavailableError; on raise nothing changes."""

    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None:
        """Drop from the priced set and from the cache. No-op if not priced."""

    def tickers(self) -> set[str]:
        """The current priced set."""
        return self.cache.tickers()
