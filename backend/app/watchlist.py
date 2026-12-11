"""Watchlist operations shared by the REST routes and chat actions (PLAN.md §6, §8, §9)."""
import logging
import sqlite3

from app.db import USER_ID, Database, new_id, now_iso
from app.market import (InvalidTickerError, MarketDataSource, MarketDataUnavailableError,
                        PriceCache, UnknownTickerError, normalize_ticker)

log = logging.getLogger(__name__)


class WatchlistError(Exception):
    """400: invalid ticker or no price could be obtained."""


class NotOnWatchlistError(Exception):
    """404 on REST; a failed action in chat."""

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker
        super().__init__(f"{ticker} is not on the watchlist")


def _item(row: sqlite3.Row, cache: PriceCache) -> dict:
    entry = cache.get(row["ticker"])
    return {
        "ticker": row["ticker"],
        "price": entry.price if entry else None,
        "session_open": entry.session_open if entry else None,
        "change_pct": entry.change_pct if entry else None,
        "added_at": row["added_at"],
    }


def _normalize(raw: str) -> str:
    try:
        return normalize_ticker(str(raw))
    except InvalidTickerError as e:
        raise WatchlistError(str(e)) from None


def list_watchlist(db: Database, cache: PriceCache, user_id: str = USER_ID) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT ticker, added_at FROM watchlist WHERE user_id = ? "
                            "ORDER BY added_at, rowid", (user_id,)).fetchall()
    return [_item(r, cache) for r in rows]


async def add_to_watchlist(db: Database, cache: PriceCache, market: MarketDataSource,
                           raw_ticker: str, user_id: str = USER_ID) -> dict:
    """Idempotent. Prices the ticker first, then writes the row, so a ticker the data
    source rejects is never stored and a stored ticker is always tradable."""
    sym = _normalize(raw_ticker)
    try:
        await market.add_ticker(sym)
    except (UnknownTickerError, MarketDataUnavailableError) as e:
        raise WatchlistError(str(e)) from None
    with db.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
                     (new_id(), user_id, sym, now_iso()))
        row = conn.execute("SELECT ticker, added_at FROM watchlist WHERE user_id = ? AND ticker = ?",
                           (user_id, sym)).fetchone()
    return _item(row, cache)


async def remove_from_watchlist(db: Database, market: MarketDataSource, raw_ticker: str,
                                user_id: str = USER_ID) -> str:
    """Removes the row; stops pricing the ticker only if it isn't held (PLAN.md §6)."""
    sym = _normalize(raw_ticker)
    with db.connect() as conn:
        deleted = conn.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?",
                               (user_id, sym)).rowcount
        held = conn.execute("SELECT 1 FROM positions WHERE user_id = ? AND ticker = ?",
                            (user_id, sym)).fetchone() is not None
    if not deleted:
        raise NotOnWatchlistError(sym)
    if not held:
        await market.remove_ticker(sym)
    return sym
