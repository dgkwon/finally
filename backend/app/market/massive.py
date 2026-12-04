"""MassiveSource: real prices from the Massive (ex-Polygon) REST API.

Two modes, decided by the first successful call:
  snapshot  Starter plan and above. One multi-ticker snapshot call per poll.
  eod       Free Basic plan (snapshot call answers 403). Daily bars, refreshed hourly.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

import httpx

from .base import MarketDataSource, MarketDataUnavailableError, UnknownTickerError
from .cache import PriceCache
from .massive_api import (
    current_price, fetch_grouped_daily, fetch_snapshots, latest_session,
    make_client, market_today, positive, previous_close, previous_weekday,
)

log = logging.getLogger(__name__)

Mode = Literal["unknown", "snapshot", "eod"]
CHUNK = 100                    # tickers per snapshot call; FinAlly normally needs one call
PROBE_TICKER = "AAPL"          # used only to detect the plan when nothing is priced yet
EOD_REFRESH_SECONDS = 3600.0
MAX_BACKOFF_SECONDS = 300.0
RATE_LIMIT_RETRY_SECONDS = 60.0  # eod mode: the free tier's limit is per minute


@dataclass
class EodDays:
    d1: date                   # latest session with data
    bars1: dict[str, dict]
    d0: date                   # the session before it
    bars0: dict[str, dict]

    def price(self, sym: str) -> tuple[float | None, float | None]:
        """(price, session_open) for sym: latest close, and the close the session before
        (falling back to the latest session's open if sym didn't trade on d0)."""
        bar = self.bars1.get(sym) or {}
        if (price := positive(bar.get("c"))) is None:
            return None, None
        prev = positive((self.bars0.get(sym) or {}).get("c")) or positive(bar.get("o"))
        return price, prev


class MassiveSource(MarketDataSource):
    def __init__(self, cache: PriceCache, *, api_key: str = "", poll_seconds: float = 15.0,
                 client: httpx.AsyncClient | None = None,
                 today: Callable[[], date] = market_today) -> None:
        super().__init__(cache)
        self._client = client or make_client(api_key)    # tests inject httpx.MockTransport
        self._poll = poll_seconds
        self._today = today
        self._wanted: set[str] = set()   # the priced set, including tickers not priced yet
        self._mode: Mode = "unknown"
        self._eod: EodDays | None = None
        self._task: asyncio.Task | None = None
        self._auth_logged = False

    @property
    def mode(self) -> Mode:
        return self._mode

    def tickers(self) -> set[str]:
        return set(self._wanted)

    # ---------------- lifecycle ----------------

    async def start(self, tickers: Iterable[str]) -> None:
        self._wanted.update(tickers)
        try:
            await self._refresh()
        except Exception as e:           # start() must not raise for network problems
            self._log_failure(e)
        missing = sorted(self._wanted - self.cache.tickers())
        log.info("Market data: Massive (%s mode, %d tickers priced)", self._mode, len(self.cache.tickers()))
        if missing:
            log.warning("Massive: not priced yet: %s", ", ".join(missing))
        self._task = asyncio.create_task(self._run(), name="market-massive")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self._client.aclose()      # idempotent in httpx

    # ---------------- priced-set changes ----------------

    async def add_ticker(self, ticker: str) -> None:
        if self.cache.get(ticker) is not None:
            self._wanted.add(ticker)
            return
        try:
            if self._mode == "unknown" or (self._mode == "eod" and self._eod is None):
                await self._refresh()                         # settles the mode first
            if self._mode == "eod":
                price, session_open = self._eod.price(ticker)  # stored day: no API call
            else:
                snap = (await fetch_snapshots(self._client, [ticker])).get(ticker)
                price = current_price(snap) if snap else None
                session_open = previous_close(snap) if snap else None
        except (httpx.HTTPError, LookupError, ValueError) as e:   # ValueError: bad JSON
            self._log_failure(e)
            raise MarketDataUnavailableError(ticker) from e
        if price is None:
            raise UnknownTickerError(ticker)
        self._wanted.add(ticker)
        if self.cache.get(ticker) is None:   # a concurrent add/poll may have seeded it meanwhile
            self.cache.seed(ticker, price, session_open)

    async def remove_ticker(self, ticker: str) -> None:
        self._wanted.discard(ticker)
        self.cache.remove(ticker)

    # ---------------- polling ----------------

    def _interval(self) -> float:
        if self._mode != "eod":
            return self._poll
        # Until the end-of-day data has loaded nothing is priced, so retry soon rather than
        # in an hour (e.g. a 429 during the startup walk-back on the 5-calls/min free tier).
        return EOD_REFRESH_SECONDS if self._eod is not None else RATE_LIMIT_RETRY_SECONDS

    async def _run(self) -> None:
        delay = self._interval()
        while True:
            await asyncio.sleep(delay)
            try:
                await self._refresh()
                delay = self._interval()
            except httpx.HTTPStatusError as e:
                self._log_failure(e)
                if e.response.status_code == 429:
                    delay = (RATE_LIMIT_RETRY_SECONDS if self._mode == "eod"
                             else min(delay * 2, MAX_BACKOFF_SECONDS))
                else:
                    delay = self._interval()
            except Exception as e:       # network errors, bad JSON: keep the last good prices
                self._log_failure(e)
                delay = self._interval()

    async def _refresh(self) -> None:
        """One poll in the current mode. In 'unknown' mode the snapshot call doubles as
        plan detection: 403 switches to eod for the life of the process."""
        if self._mode != "eod":
            try:
                await self._refresh_snapshots()
                self._mode = "snapshot"
                return
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 403 or self._mode == "snapshot":
                    raise
                log.warning("Massive: plan has no snapshot access, using end-of-day prices")
                self._mode = "eod"
        await self._refresh_eod()

    async def _refresh_snapshots(self) -> None:
        tickers = sorted(self._wanted)
        if not tickers:
            if self._mode == "unknown":
                await fetch_snapshots(self._client, [PROBE_TICKER])   # detect plan only
            return
        for i in range(0, len(tickers), CHUNK):
            snaps = await fetch_snapshots(self._client, tickers[i:i + CHUNK])
            for sym, snap in snaps.items():
                self._apply(sym, current_price(snap), previous_close(snap))

    async def _refresh_eod(self) -> None:
        if self._eod is None:
            d1, bars1 = await latest_session(self._client, before=self._today())
            d0, bars0 = await latest_session(self._client, before=d1)
            self._eod = EodDays(d1, bars1, d0, bars0)
            log.info("Massive EOD: prices from %s, change vs %s", d1, d0)
        else:
            candidate = previous_weekday(self._today())
            if candidate <= self._eod.d1:
                return                                   # nothing newer can exist yet: no call
            bars = await fetch_grouped_daily(self._client, candidate)
            if not bars:
                return                                   # holiday or not published yet; retry next hour
            self._eod = EodDays(candidate, bars, self._eod.d1, self._eod.bars1)
            log.info("Massive EOD: rolled to %s", candidate)
        for sym in list(self._wanted):
            self._apply(sym, *self._eod.price(sym))

    def _apply(self, sym: str, price: float | None, session_open: float | None) -> None:
        """Write one result. Ignores tickers removed while the poll was in flight."""
        if sym not in self._wanted or price is None:
            return
        if self.cache.get(sym) is None:
            self.cache.seed(sym, price, session_open)     # was unpriced (e.g. startup failure)
        else:
            self.cache.update(sym, price)                 # no-op if unchanged
            if session_open:
                self.cache.set_session_open(sym, session_open)

    def _log_failure(self, e: Exception) -> None:
        if isinstance(e, httpx.HTTPStatusError):
            status = e.response.status_code
            if status == 401:
                if not self._auth_logged:
                    log.error("Massive: MASSIVE_API_KEY was rejected (401); prices will not update")
                    self._auth_logged = True
                return
            log.warning("Massive request failed: HTTP %s", status)
        else:
            log.warning("Massive request failed: %s", e)   # httpx messages never contain the header
