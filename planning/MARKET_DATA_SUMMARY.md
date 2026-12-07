# Market Data — Implementation Summary

Status: **complete** (simulator and Massive client). Code in `backend/app/market/`, tests in
`backend/tests/market/` (95 passing), demo in `backend/market_demo.py`.

The detailed design docs and review that this code was built from are in `planning/archive/`
(`MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md`, `MASSIVE_API.md`, `MARKET_DATA_DESIGN.md`,
`MARKET_DATA_REVIEW.md`). Read them only if you need to change this layer. `PLAN.md` §6 remains
the requirement.

---

## 1. Architecture

```
                 MASSIVE_API_KEY set?
create_market_source(cache) ──┬── no  ──► SimulatorSource ── GBMEngine (pure math)
                              └── yes ──► MassiveSource  ── massive_api (httpx calls)
                                              │
              one writer per process          ▼
                                    ┌──────────────────┐
                                    │    PriceCache    │  dict[ticker → PriceEntry]
                                    └──────────────────┘
               many readers                   │
       ┌──────────────────────┬───────────────┼────────────────────┐
       ▼                      ▼               ▼                    ▼
GET /api/stream/prices   trade function   /api/portfolio,     LLM portfolio context
(every 500 ms, all       (get_price)      /api/watchlist      (to be built)
 priced tickers)                          (to be built)
```

- **One interface, two sources.** `MarketDataSource` (abstract) is implemented by
  `SimulatorSource` (default) and `MassiveSource` (when `MASSIVE_API_KEY` is set). Nothing
  downstream knows which one is running.
- **The cache is the only shared state.** The active source is its only writer; SSE, trades and
  portfolio valuation only read it. Everything runs on the asyncio event loop, so no locks.
- **The priced set is the cache's key set**: watchlist ∪ tickers with an open position. Callers
  change it through `add_ticker` / `remove_ticker`; a ticker leaving the set is dropped from the
  cache and the SSE payload, and is re-seeded (with a new `session_open`) if added again.
- **SSE is decoupled from the source.** The stream re-sends the whole cache every 500 ms whatever
  the source's update rate (simulator ~500 ms, Massive 15 s or hourly).

## 2. Modules

| File | Lines | Purpose |
| --- | ---: | --- |
| `__init__.py` | 12 | Public API. Downstream code imports only from `app.market`. |
| `models.py` | 37 | `PriceEntry` dataclass: `ticker, price, previous_price, session_open, timestamp`, derived `direction` and `change_pct`, and `to_dict()` giving the exact PLAN §8 SSE item. |
| `cache.py` | 56 | `PriceCache`. Writes: `seed` (create/reset; `previous_price = price`, so direction starts `flat`), `update` (only on a real change; returns `False` for an unchanged price or unpriced ticker), `set_session_open` (Massive day roll-over), `remove`. Reads: `get`, `get_price`, `tickers`, `snapshot`. Takes an injectable clock for tests. |
| `base.py` | 54 | `MarketDataSource` ABC (`start`, `stop`, `add_ticker`, `remove_ticker`, `tickers`) and the two errors callers see: `UnknownTickerError` ("Invalid ticker: XYZ", Massive only) and `MarketDataUnavailableError` ("No price available for XYZ"). |
| `tickers.py` | 20 | `normalize_ticker()`: trim, uppercase, match `^[A-Z]{1,5}(\.[A-Z]{1,2})?$`; raises `InvalidTickerError` (a `ValueError`). |
| `factory.py` | 28 | `create_market_source(cache)` reads `MASSIVE_API_KEY` and `MASSIVE_POLL_SECONDS` (default 15, minimum 2, bad value → warning + default). Imports the Massive module lazily, so a simulator run never imports `httpx`. |
| `simulator.py` | 192 | `GBMEngine`: pure, seedable price engine. `SimulatorSource`: async loop that steps the engine every 0.5 s and writes changes to the cache. Holds 27 known ticker specs (seed price, volatility, sector) and the sector correlation loadings. |
| `massive_api.py` | 110 | Stateless async helpers over `httpx`: `make_client` (Bearer auth, 10 s timeout), `fetch_snapshots`, `fetch_grouped_daily`, `latest_session`, the price-fallback chain `current_price` / `previous_close`, and New York trading-date helpers. |
| `massive.py` | 216 | `MassiveSource`: plan detection (snapshot vs end-of-day mode), polling loop with back-off, add/remove, and writing results to the cache. |
| `stream.py` | 31 | FastAPI router for `GET /api/stream/prices`: a `retry: 1000` hint, then one unnamed `data:` event with `cache.snapshot()` every 0.5 s until the client disconnects. Sets `no-cache` and `X-Accel-Buffering: no`. |

`backend/app/main.py` wires it up: loads the project-root `.env`, creates the cache and source in
the FastAPI lifespan, seeds the default watchlist, stores both on `app.state`, and includes the
stream router plus `/api/health`.

## 3. Key Design Decisions

### Cache semantics
- **Only real changes touch an entry.** `update()` with the same price is a no-op, so
  `timestamp` advances only on a real move and `direction` keeps reporting the last real move.
  The frontend appends chart points only when `timestamp` advances.
- **`session_open`** is the `change_pct` baseline: the seed price for the simulator, the previous
  session's close for Massive. `change_pct` is 0 when `session_open` is 0.
- **Idempotent add.** Adding an already-priced ticker leaves its entry (and `session_open`)
  untouched. On error, `add_ticker` changes nothing.

### Simulator
- **GBM with correlated shocks:** `z = β_m·market + β_s·sector + √(1−β_m²−β_s²)·idio`, with
  per-sector loadings (tech 0.5/0.5, finance 0.5/0.4, …, other 0.4/0). One market draw per tick
  and one draw per sector per tick.
- **Only about a third of tickers move per tick** (`MOVE_FRACTION = 1/3`), so the grid doesn't
  flash constantly. `dt` is scaled by `1/MOVE_FRACTION`, so volatility per wall-clock second does
  not depend on that fraction.
- **Time runs at 20× speed** (`SPEED`), so moves are visible in a demo.
- **Random events:** probability 0.0005 per ticker per tick, a ±2–5% jump, logged.
- **Prices are published rounded to cents.** The engine keeps full precision internally but
  reports a change only when the cent value changes. There is a $1 floor.
- **Unknown tickers** get a stable seed price ($50–$300 from SHA-256 of the symbol; never the
  built-in `hash()`), 30% volatility and 5% drift.
- **Fault tolerant:** an exception in one tick is logged and the loop carries on.
- **Not persisted** (accepted per PLAN §6): after a restart every ticker starts again from its seed.

### Massive
- **Mode is decided by the first successful call.** A snapshot call that succeeds → `snapshot`
  mode (Starter plan and above). A 403 → `eod` mode (free plan) for the life of the process. A
  403 once already in snapshot mode is treated as an error and does not demote.
- **Snapshot mode:** one call per poll for all tickers (in chunks of 100). Price = last trade →
  minute close → day close → previous close; values ≤ 0 count as missing (they appear just after
  the overnight reset). `session_open` = previous close, refreshed every poll so it rolls over daily.
- **End-of-day mode:** grouped-daily bars for the latest session and the one before. It walks back
  over weekends for free and pays one call per holiday, up to 5. Refreshed hourly; it calls only
  when a newer weekday could exist. Adding a ticker reads the stored day, with no API call.
- **Back-off:** a 429 doubles the interval up to 300 s in snapshot mode, and retries after 60 s in
  eod mode. A success resets it. Until eod data has loaded, it retries every 60 s, not every hour.
- **Failures never raise out of `start()` or the poll loop.** A failed poll leaves the cache as it
  was. Unpriced tickers are seeded by the next successful poll. A 401 is logged once.
- **Errors on add:** the API answers without the ticker → `UnknownTickerError`. A network error,
  HTTP error, bad JSON or wrong reply shape → `MarketDataUnavailableError`.
- **Race safety:** `_wanted` tracks the intended priced set. Results for a ticker removed while a
  poll was in flight are ignored, and an add does not overwrite an entry seeded concurrently.
- **Security:** the key goes in an `Authorization: Bearer` header, never in the query string, so it
  stays out of URLs and logs.
- `tzdata` is a dependency so `America/New_York` resolves on slim Docker images.

## 4. Test Suite

Run with `cd backend && uv run pytest` (pytest-asyncio in auto mode). **95 tests, all passing,
about 3 s.** No test touches the network: Massive runs against `tests/market/fake_massive.py`, an
`httpx.MockTransport` fake with scripted snapshots, grouped-daily bars, status codes, network
errors and malformed JSON.

| File | Tests | Covers |
| --- | ---: | --- |
| `test_tickers_cache.py` | 24 | Ticker normalisation (valid, invalid, `BRK.B`); cache lifecycle with a fake clock; unchanged prices don't touch `timestamp`; re-seed resets `session_open`; `change_pct` with a zero baseline; exact SSE item shape. |
| `test_simulator.py` | 18 | Seed prices, stable unknown-ticker seeds, valid sector loadings, determinism with a seeded RNG, only changed tickers reported, price floor, move fraction ≈ 1/3, `dt` scaling, GBM mean/variance, same-sector correlation > cross-sector, events, remove/re-add; source seeding, ticking, stop, and surviving a bad tick. |
| `test_massive.py` | 40 | Price fallback chain, weekday/holiday walk-back, fetchers; snapshot-mode start, poll and `session_open` roll-over; add (one call, unknown ticker, network errors, mode detection on first add); chunking; back-off and its reset; 403 not demoting; 401 logged once; startup failure then recovery; empty priced set (plan probe / no call); remove during a poll; eod mode, roll-over, not-yet-published data, rate limits, hourly interval; malformed replies and junk items. |
| `test_stream_factory.py` | 8 | SSE frames (retry hint, `data:` events, empty cache, live changes); route registration; factory choice and `MASSIVE_POLL_SECONDS` parsing. |
| `test_conformance.py` | 5 | The ABC cannot be instantiated; both sources pass the same interface contract (seed on start, add/remove, idempotent add, idempotent `stop`). |

## 5. Demo App

`backend/market_demo.py` is a terminal demo that runs the real `SimulatorSource` and `PriceCache`
(no FastAPI) and shows that the simulator produces live prices. It is documented in full in
`backend/README.md`.

```bash
cd backend
uv run python market_demo.py                    # 30 s, default watchlist, live board
uv run python market_demo.py -s 60 --seed 42    # longer, reproducible
uv run python market_demo.py -t AAPL ZZZZ BRK.B # any valid symbols (validated like the API)
uv run python market_demo.py --plain            # log lines instead of the redrawn board
```

- **Live board** (redrawn every 0.5 s, like SSE): price (flashed green/red only on a real change),
  previous price, session open, change %, direction arrow, and a 30-point Unicode sparkline.
- **Summary at the end:** per-ticker open/last/low/high/update count, then PASS/FAIL checks.
  Every price is positive; every ticker moved; about 33% of tickers change per tick; and the
  average return correlation is higher for same-sector pairs than cross-sector pairs.

## 6. Usage for Downstream Code

Import only from `app.market`:

```python
from app.market import (
    PriceCache, PriceEntry, MarketDataSource, create_market_source, stream_router,
    normalize_ticker, InvalidTickerError, UnknownTickerError, MarketDataUnavailableError,
)
```

**Startup** (PLAN §6 order). `main.py` currently seeds `DEFAULT_WATCHLIST`; replace that with the
priced set from the DB once it exists:

```python
@asynccontextmanager
async def lifespan(app):
    init_db()                                        # 1. DB
    cache = PriceCache()
    market = create_market_source(cache)
    await market.start(load_priced_tickers())        # 2. watchlist ∪ positions; never raises for network problems
    app.state.cache, app.state.market = cache, market
    snapshots = asyncio.create_task(snapshot_loop()) # 3. snapshot task
    try:
        yield                                        # 4. serve
    finally:
        snapshots.cancel(); await market.stop()

app.include_router(stream_router)   # before mounting static files at "/"
```

**Reading prices** (trade function, portfolio, watchlist, LLM context):

```python
price = cache.get_price(ticker)       # float | None → None means "No price available for XYZ"
entry = cache.get(ticker)             # PriceEntry | None: .price .session_open .change_pct .direction
```

**Validating input.** Every ticker from the API, trades or LLM actions goes through
`normalize_ticker(raw)` first. It raises `InvalidTickerError` → 400 `"Invalid ticker: XYZ"`.

**Watchlist add / remove**, keeping the priced set = watchlist ∪ positions:

```python
# add: price first, then write the DB row, so an unknown ticker is never stored
try:
    await market.add_ticker(sym)       # on return the ticker has a cached price
except UnknownTickerError as e:        # Massive only
    raise HTTPException(400, str(e))   # "Invalid ticker: XYZ"
except MarketDataUnavailableError as e:
    raise HTTPException(400, str(e))   # "No price available for XYZ"

# remove from watchlist: only stop pricing if not held
if not has_position(sym):
    await market.remove_ticker(sym)
```

**Trades:**
- Buying requires a price, so the ticker is already priced and no `add_ticker` call is needed.
- After a sell closes a position, call `market.remove_ticker(sym)` if the ticker is not on the
  watchlist.

**Rules for callers:**
- Never write to the cache directly; only the source does.
- Do not keep a `PriceEntry` across awaits expecting it to stay current; read it again.
- `market.tickers()` is the current priced set (for Massive it includes tickers not priced yet).
- The SSE payload holds every priced ticker, including held tickers that aren't on the
  watchlist. Watchlist rows come from `/api/watchlist`, not from the SSE keys.
