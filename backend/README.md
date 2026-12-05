# FinAlly backend

FastAPI app managed with `uv`. So far only the market data layer is built (`app/market/`); the design is in `planning/MARKET_DATA_DESIGN.md`.

```bash
cd backend
uv sync                                   # install dependencies
uv run pytest -q                          # unit tests (no network: Massive is faked)
uv run uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 5
curl -N localhost:8000/api/stream/prices  # one SSE frame every ~500 ms
uv run python market_demo.py              # live terminal demo of the simulator (-h for options)
```

The simulator runs by default. Set `MASSIVE_API_KEY` in the project-root `.env` to use real Massive prices. Run a single worker: the price cache lives in process memory.

## `app/market/`

| Module | Role |
| --- | --- |
| `tickers.py` | `normalize_ticker`, `InvalidTickerError` |
| `models.py`, `cache.py` | `PriceEntry`, `PriceCache` (the only store of current prices) |
| `base.py` | `MarketDataSource` ABC, `UnknownTickerError`, `MarketDataUnavailableError` |
| `factory.py` | `create_market_source()`: Massive if `MASSIVE_API_KEY` is set, else the simulator |
| `simulator.py` | `GBMEngine` (pure, seedable) and `SimulatorSource` |
| `massive_api.py`, `massive.py` | Stateless Massive REST helpers, and `MassiveSource` (snapshot / end-of-day modes) |
| `stream.py` | `GET /api/stream/prices` |

Other backend code should import only from `app.market`.

## Market simulator demo (`market_demo.py`)

A terminal program that shows the market data simulator producing live prices, with no server or browser. It runs the app's own `SimulatorSource` and `PriceCache`, not a copy. It always uses the simulator, even when `MASSIVE_API_KEY` is set, and it doesn't touch the database.

### Running it

```powershell
cd backend
uv run python market_demo.py                       # 30 s, default 10-ticker watchlist, live board
uv run python market_demo.py -s 60                 # run for 60 seconds
uv run python market_demo.py --seed 42             # same prices on every run
uv run python market_demo.py -t AAPL TSLA BRK.B ZZZZ   # your own symbols (unknown ones work too)
uv run python market_demo.py --plain               # one text line per tick instead of the live board
uv run python market_demo.py -h                    # list the options
```

If `uv` isn't on your PATH, use the venv's Python: `.venv\Scripts\python.exe market_demo.py` on Windows, `.venv/bin/python market_demo.py` on macOS/Linux. Press **Ctrl+C** to stop early; the summary still prints.

| Option | Default | Meaning |
| --- | --- | --- |
| `-s`, `--seconds` | `30` | How long to run |
| `-t`, `--tickers` | the 10 default watchlist tickers | Symbols to simulate. Each is trimmed, uppercased and validated like an API request; duplicates are dropped, and an invalid one stops the demo with a one-line error such as `Invalid ticker: BAD!` |
| `--seed` | none (random) | Seed the random generator, so a run can be repeated exactly |
| `--plain` | off | Print one line per tick listing the tickers that changed, instead of redrawing a board. Use it to pipe the output to a file, or in a terminal without ANSI support |

### What you see

**While it runs**, the screen redraws every 0.5 s, the same pace as `/api/stream/prices`. There is one row per ticker:

| Column | Meaning |
| --- | --- |
| PRICE | Current cached price. It flashes green or red only on a tick where the price actually changed, the rule the frontend uses |
| PREV | `previous_price`, the price before the last real update |
| OPEN | `session_open`, the seed price; the baseline for change % |
| CHG % | `change_pct` against the session open, green if up and red if down |
| DIR | `direction` of the last real move: ▲ up, ▼ down, • flat (not moved yet) |
| SPARKLINE | The last 30 samples, scaled to the ticker's own range |

The footer shows how many tickers changed on this tick.

**At the end** it prints a summary table (sector, open, last, change %, low, high, and how many times each price updated) and four checks:

| Check | Passes when | What it shows |
| --- | --- | --- |
| Positive prices | every ticker's price is > 0 | the cache holds a valid price for every ticker |
| Tickers moved | every ticker updated at least once | the background task is running and writes to the cache |
| Share changing per tick | the average is between 10% and 60% | only a subset of tickers moves each tick (designed for about a third), so the grid doesn't flash all at once |
| Sector correlation | same-sector pairs have a higher average return correlation than cross-sector pairs | the correlated market and sector moves work |

If all four pass it prints **"Simulator is generating market data."**

### Notes

- The checks are statistical. On a very short run (under about 5 s), the change-share or correlation check can fail by chance. Run longer with `-s`.
- The correlation check needs at least two tickers in one sector and at least one pair across sectors. If there aren't enough, it is skipped and a note is printed.
- Known tickers start from fixed seed prices (`KNOWN_TICKERS` in `app/market/simulator.py`). An unknown symbol such as `ZZZZ` gets a price between $50 and $300 that is the same on every run. A large jump of 2–5% on one ticker is one of the simulator's random events.
- The sparkline and the low/high come from samples taken every 0.5 s, so a move that is reversed within the same half second is not shown.
