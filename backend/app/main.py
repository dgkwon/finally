"""FastAPI app: lifespan (DB, market data, snapshots), API routers, then static files."""
import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager, closing
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import db
from app.api import portfolio_router, watchlist_router
from app.chat import preload_llm
from app.chat import router as chat_router
from app.market import PriceCache, create_market_source, stream_router
from app.services import record_snapshot, snapshot_loop

load_dotenv(Path(__file__).resolve().parents[2] / ".env")   # project-root .env; real env vars win
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"   # <backend>/static (Next.js export)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup order (PLAN §6): init DB, start + seed market data, snapshot task, then serve.
    db.init_db()
    with closing(db.connect()) as conn:
        priced = db.priced_tickers(conn)                 # watchlist ∪ positions
    cache = PriceCache()
    market = create_market_source(cache)
    await market.start(sorted(priced))
    app.state.cache, app.state.market = cache, market
    try:
        record_snapshot(cache)                           # a first P&L point at startup
    except Exception:
        log.exception("startup snapshot failed")
    snapshots = asyncio.create_task(snapshot_loop(cache), name="portfolio-snapshots")
    # Warm up litellm in the background (slow import); no-op in mock mode or without a key.
    preload = asyncio.create_task(preload_llm(), name="llm-preload")
    try:
        yield
    finally:
        for task in (preload, snapshots):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)
app.include_router(stream_router)
app.include_router(portfolio_router)
app.include_router(watchlist_router)
app.include_router(chat_router)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}


# Static frontend last, so every /api route takes precedence. Absent in local dev.
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
