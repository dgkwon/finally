"""GBM market simulator: the default MarketDataSource (no MASSIVE_API_KEY)."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import math
import random
from collections.abc import Iterable
from dataclasses import dataclass

from .base import MarketDataSource
from .cache import PriceCache

log = logging.getLogger(__name__)

TICK_SECONDS = 0.5
SECONDS_PER_YEAR = 252 * 6.5 * 3600   # trading seconds in a year
SPEED = 20.0                          # simulated seconds per wall-clock second
MOVE_FRACTION = 1 / 3                 # share of tickers that move each tick
EVENT_PROB = 0.0005                   # per ticker per tick
EVENT_MIN, EVENT_MAX = 0.02, 0.05
PRICE_FLOOR = 1.0
DEFAULT_VOL, DEFAULT_DRIFT = 0.30, 0.05


@dataclass(frozen=True)
class TickerSpec:
    seed_price: float
    volatility: float
    drift: float = DEFAULT_DRIFT
    sector: str = "other"


SECTOR_LOADINGS: dict[str, tuple[float, float]] = {   # (beta_market, beta_sector)
    "tech": (0.50, 0.50),
    "finance": (0.50, 0.40),
    "consumer": (0.40, 0.35),
    "energy": (0.35, 0.55),
    "auto": (0.45, 0.30),
    "crypto": (0.30, 0.60),
    "other": (0.40, 0.00),
}

KNOWN_TICKERS: dict[str, TickerSpec] = {
    # default watchlist
    "AAPL": TickerSpec(190, 0.25, sector="tech"),
    "GOOGL": TickerSpec(175, 0.28, sector="tech"),
    "MSFT": TickerSpec(420, 0.24, sector="tech"),
    "AMZN": TickerSpec(185, 0.30, sector="tech"),
    "TSLA": TickerSpec(250, 0.55, sector="auto"),
    "NVDA": TickerSpec(180, 0.45, sector="tech"),
    "META": TickerSpec(600, 0.35, sector="tech"),
    "JPM": TickerSpec(240, 0.20, sector="finance"),
    "V": TickerSpec(330, 0.18, sector="finance"),
    "NFLX": TickerSpec(110, 0.35, sector="tech"),
    # other well-known symbols users are likely to add
    "AMD": TickerSpec(160, 0.45, sector="tech"),
    "INTC": TickerSpec(35, 0.40, sector="tech"),
    "ORCL": TickerSpec(200, 0.35, sector="tech"),
    "CRM": TickerSpec(260, 0.32, sector="tech"),
    "MA": TickerSpec(520, 0.20, sector="finance"),
    "BAC": TickerSpec(45, 0.25, sector="finance"),
    "GS": TickerSpec(550, 0.25, sector="finance"),
    "PYPL": TickerSpec(70, 0.35, sector="finance"),
    "BRK.B": TickerSpec(480, 0.15, sector="finance"),
    "WMT": TickerSpec(100, 0.18, sector="consumer"),
    "KO": TickerSpec(70, 0.15, sector="consumer"),
    "DIS": TickerSpec(110, 0.25, sector="consumer"),
    "NKE": TickerSpec(75, 0.30, sector="consumer"),
    "MCD": TickerSpec(300, 0.18, sector="consumer"),
    "XOM": TickerSpec(115, 0.25, sector="energy"),
    "CVX": TickerSpec(155, 0.25, sector="energy"),
    "COIN": TickerSpec(300, 0.70, sector="crypto"),
}


def stable_seed_price(sym: str) -> float:
    """$50.00-$300.00, identical on every process and machine (unlike built-in hash())."""
    return 50 + int(hashlib.sha256(sym.encode()).hexdigest(), 16) % 25001 / 100


def spec_for(sym: str) -> TickerSpec:
    return KNOWN_TICKERS.get(sym) or TickerSpec(stable_seed_price(sym), DEFAULT_VOL)


class GBMEngine:
    """Pure price engine: no asyncio, no clock, no cache. Deterministic for a seeded rng."""

    def __init__(self, rng: random.Random | None = None, *, speed: float = SPEED,
                 move_fraction: float = MOVE_FRACTION, event_prob: float = EVENT_PROB) -> None:
        self.rng = rng or random.Random()
        self.move_fraction = move_fraction
        self.event_prob = event_prob
        # Δt per move, in years. A mover takes the whole time since its expected last move,
        # so variance per wall-clock second does not depend on move_fraction.
        self.dt = TICK_SECONDS * speed / SECONDS_PER_YEAR / max(move_fraction, 1e-9)
        self._specs: dict[str, TickerSpec] = {}
        self._price: dict[str, float] = {}       # full precision
        self._published: dict[str, float] = {}   # last value handed out (cents)

    def add(self, sym: str) -> float:
        """Start simulating sym (idempotent). Returns its current published price."""
        if sym not in self._specs:
            spec = spec_for(sym)
            self._specs[sym] = spec
            self._price[sym] = float(spec.seed_price)
            self._published[sym] = round(self._price[sym], 2)
        return self._published[sym]

    def remove(self, sym: str) -> None:
        for d in (self._specs, self._price, self._published):
            d.pop(sym, None)

    def step(self) -> dict[str, float]:
        """Advance one tick. Returns {sym: new published price} for tickers whose price changed."""
        if not self._specs:
            return {}
        gauss, rand = self.rng.gauss, self.rng.random
        market = gauss(0, 1)
        sector_shock: dict[str, float] = {}
        touched: list[str] = []

        for sym, spec in self._specs.items():
            moved = False
            if rand() < self.move_fraction:
                bm, bs = SECTOR_LOADINGS.get(spec.sector, SECTOR_LOADINGS["other"])
                if spec.sector not in sector_shock:          # drawn lazily, once per sector per tick
                    sector_shock[spec.sector] = gauss(0, 1)
                z = bm * market + bs * sector_shock[spec.sector] + math.sqrt(1 - bm * bm - bs * bs) * gauss(0, 1)
                sigma = spec.volatility
                self._price[sym] *= math.exp((spec.drift - sigma * sigma / 2) * self.dt
                                             + sigma * math.sqrt(self.dt) * z)
                moved = True
            if rand() < self.event_prob:
                jump = self.rng.uniform(EVENT_MIN, EVENT_MAX) * self.rng.choice((1, -1))
                self._price[sym] *= 1 + jump
                log.info("sim event: %s %+.1f%%", sym, jump * 100)
                moved = True
            if moved:
                self._price[sym] = max(self._price[sym], PRICE_FLOOR)
                touched.append(sym)

        changes: dict[str, float] = {}
        for sym in touched:
            published = round(self._price[sym], 2)
            if published != self._published[sym]:
                self._published[sym] = published
                changes[sym] = published
        return changes


class SimulatorSource(MarketDataSource):
    """Async glue: seeds the cache from the engine and writes each tick's changes."""

    def __init__(self, cache: PriceCache, engine: GBMEngine | None = None,
                 tick_seconds: float = TICK_SECONDS) -> None:
        super().__init__(cache)
        self.engine = engine or GBMEngine()
        self.tick_seconds = tick_seconds
        self._task: asyncio.Task | None = None

    async def start(self, tickers: Iterable[str]) -> None:
        for sym in tickers:
            await self.add_ticker(sym)
        self._task = asyncio.create_task(self._run(), name="market-simulator")
        log.info("Market data: simulator (%d tickers)", len(self.cache.tickers()))

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def add_ticker(self, ticker: str) -> None:
        if self.cache.get(ticker) is None:
            self.cache.seed(ticker, self.engine.add(ticker))   # session_open = seed price

    async def remove_ticker(self, ticker: str) -> None:
        self.engine.remove(ticker)
        self.cache.remove(ticker)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.tick_seconds)
            try:
                for sym, price in self.engine.step().items():
                    self.cache.update(sym, price)
            except Exception:                        # one bad tick must not kill the feed
                log.exception("simulator tick failed")
