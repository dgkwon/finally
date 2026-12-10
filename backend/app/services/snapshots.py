"""Portfolio value snapshots for the P&L chart (PLAN §7)."""
import asyncio
import logging
from contextlib import closing

from app import db
from app.market import PriceCache

from ._valuation import build_portfolio

log = logging.getLogger(__name__)
SNAPSHOT_SECONDS = 30.0


def record_snapshot(cache: PriceCache) -> dict:
    """Value the portfolio at current prices and store it. Returns {total_value, recorded_at}."""
    with closing(db.connect()) as conn:
        total = build_portfolio(conn, cache)["total_value"]
        return db.insert_snapshot(conn, total)


def list_history() -> list[dict]:
    """All snapshots, oldest first (GET /api/portfolio/history)."""
    with closing(db.connect()) as conn:
        return [{"total_value": s["total_value"], "recorded_at": s["recorded_at"]}
                for s in db.list_snapshots(conn)]


async def snapshot_loop(cache: PriceCache, interval: float = SNAPSHOT_SECONDS) -> None:
    """Record a snapshot every `interval` seconds until cancelled. One failure is logged
    and does not stop the loop."""
    while True:
        await asyncio.sleep(interval)
        try:
            record_snapshot(cache)
        except Exception:
            log.exception("portfolio snapshot failed")
