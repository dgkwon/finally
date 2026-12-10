"""Portfolio reads and the one shared trade function (PLAN §7 Trade Rules).
Used by the REST routers and by LLM chat actions alike."""
import math
from contextlib import closing

from app import db
from app.market import InvalidTickerError, MarketDataSource, PriceCache, normalize_ticker

from ._valuation import build_portfolio
from .errors import ServiceError
from .snapshots import record_snapshot

SELL_TOLERANCE = 1e-9


def fmt_qty(q: float) -> str:
    """Up to 4 decimals, no trailing zeros: 2 -> '2', 0.5 -> '0.5'."""
    s = f"{q:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def to_ticker(raw) -> str:
    """Trim, uppercase and validate; ServiceError(400, 'Invalid ticker: X') otherwise."""
    try:
        return normalize_ticker(str(raw))
    except InvalidTickerError as e:
        raise ServiceError(400, str(e)) from None


def get_portfolio(cache: PriceCache) -> dict:
    with closing(db.connect()) as conn:
        return build_portfolio(conn, cache)


async def execute_trade(ticker: str, quantity: float, side: str, *,
                        cache: PriceCache, market: MarketDataSource) -> dict:
    """Run a market order at the cached price. Checks, in order: ticker format, price,
    quantity, cash/shares. Returns the §8 `trade` object; raises ServiceError(400)."""
    sym = to_ticker(ticker)
    price = cache.get_price(sym)
    if price is None:
        raise ServiceError(400, f"No price available for {sym}")
    try:
        qty = round(float(quantity), 4)
    except (TypeError, ValueError):
        qty = 0.0
    if not (math.isfinite(qty) and qty > 0):
        raise ServiceError(400, "Quantity must be greater than 0")
    if side not in ("buy", "sell"):
        raise ServiceError(400, f"Invalid side: {side}")

    closed = False
    with closing(db.connect()) as conn:
        # No await inside: the whole read-check-write runs as one BEGIN IMMEDIATE transaction.
        with db.transaction(conn):
            cash = db.get_cash(conn)
            pos = db.get_position(conn, sym)
            held = pos["quantity"] if pos else 0.0
            value = qty * price
            if side == "buy":
                if cash < value:
                    raise ServiceError(
                        400, f"Insufficient cash: need ${value:.2f}, have ${cash:.2f}")
                new_qty = held + qty
                avg = ((held * pos["avg_cost"]) + value) / new_qty if pos else price
                db.upsert_position(conn, sym, new_qty, avg)
                db.set_cash(conn, cash - value)
            else:
                if qty > held + SELL_TOLERANCE:
                    raise ServiceError(400, f"Insufficient shares: hold {fmt_qty(held)}")
                remaining = held - qty
                if remaining < SELL_TOLERANCE:
                    db.delete_position(conn, sym)
                    closed = True
                else:
                    db.upsert_position(conn, sym, remaining, pos["avg_cost"])
                db.set_cash(conn, cash + value)
            trade = db.insert_trade(conn, sym, side, qty, price)
        watched = closed and db.get_watchlist_entry(conn, sym) is not None

    record_snapshot(cache)
    if closed and not watched:
        await market.remove_ticker(sym)   # leaves the priced set (PLAN §6)
    return trade
