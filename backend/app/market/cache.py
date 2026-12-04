"""In-memory price cache: the single source of current prices for the whole backend."""
import time
from collections.abc import Callable

from .models import PriceEntry


class PriceCache:
    """Latest price per priced ticker. One writer (the active source), many readers.
    Everything runs on the asyncio event loop, so no lock is needed."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._entries: dict[str, PriceEntry] = {}
        self._clock = clock

    # ---- writes: called only by the active MarketDataSource ----

    def seed(self, ticker: str, price: float, session_open: float | None = None) -> PriceEntry:
        """Create (or reset) an entry. previous_price = price, so direction starts 'flat'."""
        entry = PriceEntry(ticker, price, price, session_open or price, self._clock())
        self._entries[ticker] = entry
        return entry

    def update(self, ticker: str, price: float) -> bool:
        """Record a real price change. Returns False and changes nothing when the ticker
        isn't priced (any more) or the price is unchanged, so timestamp and direction
        keep describing the last real move (PLAN.md §6)."""
        entry = self._entries.get(ticker)
        if entry is None or price == entry.price:
            return False
        entry.previous_price, entry.price, entry.timestamp = entry.price, price, self._clock()
        return True

    def set_session_open(self, ticker: str, value: float) -> None:
        """Massive only: the previous close rolls over once per trading day."""
        if (entry := self._entries.get(ticker)) is not None:
            entry.session_open = value

    def remove(self, ticker: str) -> None:
        self._entries.pop(ticker, None)

    # ---- reads: anyone ----

    def get(self, ticker: str) -> PriceEntry | None:
        return self._entries.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        entry = self._entries.get(ticker)
        return entry.price if entry else None

    def tickers(self) -> set[str]:
        return set(self._entries)

    def snapshot(self) -> dict[str, dict]:
        """The SSE payload: every priced ticker."""
        return {t: e.to_dict() for t, e in self._entries.items()}
