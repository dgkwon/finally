"""FastAPI app. Only the market data layer is wired so far; the database, portfolio,
watchlist, chat and static-file parts are added as those components are built."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from app.market import PriceCache, create_market_source, stream_router

load_dotenv(Path(__file__).resolve().parents[2] / ".env")   # project-root .env; real env vars win
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# Until the database exists, the priced set is the default watchlist (PLAN.md §7).
# Replace with load_priced_tickers() (watchlist ∪ positions) once init_db() is in place.
DEFAULT_WATCHLIST = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup order (PLAN.md §6): init DB, start + seed market data, snapshot task, then serve.
    cache = PriceCache()
    market = create_market_source(cache)
    await market.start(DEFAULT_WATCHLIST)
    app.state.cache, app.state.market = cache, market
    try:
        yield
    finally:
        await market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)
app.include_router(stream_router)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}
