# FinAlly backend

FastAPI app managed with `uv`. So far only the market data layer is built (`app/market/`); the design is in `planning/MARKET_DATA_DESIGN.md`.

```bash
cd backend
uv sync                                   # install dependencies
uv run pytest -q                          # unit tests (no network: Massive is faked)
uv run uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 5
curl -N localhost:8000/api/stream/prices  # one SSE frame every ~500 ms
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
