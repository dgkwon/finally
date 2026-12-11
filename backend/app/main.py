"""FastAPI app: API routes, SSE stream, background tasks and the static frontend."""
import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

load_dotenv(Path(__file__).resolve().parents[2] / ".env")   # project-root .env; real env vars win

from app.api import router as api_router  # noqa: E402
from app.chat.llm import warm_up  # noqa: E402
from app.db import Database, resolve_db_path  # noqa: E402
from app.market import PriceCache, create_market_source, stream_router  # noqa: E402
from app.portfolio import snapshot_loop  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"   # backend/static (/app/static in Docker)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup order (PLAN.md §6): init DB, start + seed market data, snapshot task, then serve.
    db = Database(resolve_db_path())
    db.init()
    log.info("Database ready at %s", db.path)
    cache = PriceCache()
    market = create_market_source(cache)
    await market.start(db.priced_tickers())
    app.state.db, app.state.cache, app.state.market = db, cache, market
    snapshots = asyncio.create_task(snapshot_loop(db, cache), name="portfolio-snapshots")
    warm = asyncio.create_task(warm_up(), name="llm-warm-up")
    try:
        yield
    finally:
        for task in (snapshots, warm):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)
app.include_router(api_router)
app.include_router(stream_router)

# Mounted last so every /api route takes precedence; "/" serves index.html.
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
else:
    log.info("No frontend build at %s; serving the API only", STATIC_DIR)
