"""Watchlist reads and changes, keeping the priced set = watchlist ∪ positions."""
from contextlib import closing

from app import db
from app.market import (
    MarketDataSource, MarketDataUnavailableError, PriceCache, UnknownTickerError,
)

from .errors import ServiceError
from .portfolio import to_ticker


def _entry(row: dict, cache: PriceCache) -> dict:
    e = cache.get(row["ticker"])
    return {
        "ticker": row["ticker"],
        "price": e.price if e else None,
        "session_open": e.session_open if e else None,
        "change_pct": e.change_pct if e else None,
        "added_at": row["added_at"],
    }


def list_watchlist(cache: PriceCache) -> list[dict]:
    with closing(db.connect()) as conn:
        return [_entry(r, cache) for r in db.list_watchlist(conn)]


async def add_watchlist_ticker(ticker: str, *, cache: PriceCache,
                               market: MarketDataSource) -> dict:
    """Price the ticker first, then store it, so an unknown ticker is never saved.
    Idempotent: an already-watched ticker returns its existing entry."""
    sym = to_ticker(ticker)
    try:
        await market.add_ticker(sym)
    except (UnknownTickerError, MarketDataUnavailableError) as e:
        raise ServiceError(400, str(e)) from None
    with closing(db.connect()) as conn:
        row = db.add_watchlist(conn, sym)
    return _entry(row, cache)


async def remove_watchlist_ticker(ticker: str, *, cache: PriceCache,
                                  market: MarketDataSource) -> None:
    """ServiceError(404) if not watched. A held ticker stays priced."""
    sym = to_ticker(ticker)
    with closing(db.connect()) as conn:
        if not db.remove_watchlist(conn, sym):
            raise ServiceError(404, f"{sym} is not on the watchlist")
        held = db.get_position(conn, sym) is not None
    if not held:
        await market.remove_ticker(sym)
