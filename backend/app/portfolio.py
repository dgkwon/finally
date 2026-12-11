"""Portfolio: the one shared trade function (PLAN.md §7 Trade Rules), valuation and snapshots."""
import asyncio
import logging
import math
import sqlite3
from dataclasses import dataclass

from app.db import USER_ID, Database, new_id, now_iso
from app.market import InvalidTickerError, MarketDataSource, PriceCache, normalize_ticker

log = logging.getLogger(__name__)

SHARE_EPSILON = 1e-9          # absorbs float error after fractional buys
SNAPSHOT_INTERVAL = 30.0      # seconds


class TradeError(Exception):
    """A business-rule failure. str(e) is the exact PLAN.md §7 message (400 detail / chat error)."""


@dataclass(slots=True)
class TradeResult:
    id: str
    ticker: str
    side: str
    quantity: float
    price: float
    executed_at: str

    def to_dict(self) -> dict:
        return {"id": self.id, "ticker": self.ticker, "side": self.side, "quantity": self.quantity,
                "price": self.price, "executed_at": self.executed_at}


def fmt_qty(q: float) -> str:
    """Up to 4 decimals, trailing zeros dropped: 2 -> '2', 0.5 -> '0.5'."""
    return f"{q:.4f}".rstrip("0").rstrip(".") or "0"


def _validate_quantity(quantity: float) -> float:
    try:
        q = float(quantity)
    except (TypeError, ValueError):
        raise TradeError("Quantity must be greater than 0") from None
    if not math.isfinite(q) or q <= 0:
        raise TradeError("Quantity must be greater than 0")
    q = round(q, 4)
    if q <= 0:
        raise TradeError("Quantity must be greater than 0")
    return q


def _is_watched(conn: sqlite3.Connection, ticker: str, user_id: str) -> bool:
    return conn.execute("SELECT 1 FROM watchlist WHERE user_id = ? AND ticker = ?",
                        (user_id, ticker)).fetchone() is not None


async def execute_trade(db: Database, cache: PriceCache, market: MarketDataSource,
                        ticker: str, quantity: float, side: str,
                        user_id: str = USER_ID) -> TradeResult:
    """Validate and execute a market order. Check order: ticker format, price, quantity,
    then cash/shares; the first failure raises TradeError. Used by REST and chat alike."""
    try:
        sym = normalize_ticker(str(ticker))
    except InvalidTickerError as e:
        raise TradeError(str(e)) from None
    price = cache.get_price(sym)
    if price is None:
        raise TradeError(f"No price available for {sym}")
    qty = _validate_quantity(quantity)
    if side not in ("buy", "sell"):
        raise TradeError(f"Invalid side: {side}")

    ts = now_iso()
    closed_unwatched = False
    with db.transaction() as conn:
        cash = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?",
                            (user_id,)).fetchone()["cash_balance"]
        pos = conn.execute("SELECT quantity, avg_cost FROM positions WHERE user_id = ? AND ticker = ?",
                           (user_id, sym)).fetchone()
        held = pos["quantity"] if pos else 0.0
        cost = qty * price

        if side == "buy":
            if cash < cost:
                raise TradeError(f"Insufficient cash: need ${cost:.2f}, have ${cash:.2f}")
            new_qty = held + qty
            new_avg = ((held * pos["avg_cost"]) + cost) / new_qty if pos else price
            conn.execute("UPDATE users_profile SET cash_balance = ? WHERE id = ?", (cash - cost, user_id))
            if pos:
                conn.execute("UPDATE positions SET quantity = ?, avg_cost = ?, updated_at = ? "
                             "WHERE user_id = ? AND ticker = ?", (new_qty, new_avg, ts, user_id, sym))
            else:
                conn.execute("INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
                             "VALUES (?, ?, ?, ?, ?, ?)", (new_id(), user_id, sym, new_qty, new_avg, ts))
        else:
            if qty > held + SHARE_EPSILON:
                raise TradeError(f"Insufficient shares: hold {fmt_qty(held)}")
            remaining = held - qty
            conn.execute("UPDATE users_profile SET cash_balance = ? WHERE id = ?", (cash + cost, user_id))
            if remaining < SHARE_EPSILON:
                conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, sym))
                closed_unwatched = not _is_watched(conn, sym, user_id)
            else:
                conn.execute("UPDATE positions SET quantity = ?, updated_at = ? "
                             "WHERE user_id = ? AND ticker = ?", (remaining, ts, user_id, sym))

        trade = TradeResult(new_id(), sym, side, qty, price, ts)
        conn.execute("INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (trade.id, user_id, sym, side, qty, price, ts))

    log.info("Trade executed: %s %s %s @ %.2f", side, fmt_qty(qty), sym, price)
    if closed_unwatched:
        await market.remove_ticker(sym)       # left the priced set: neither held nor watched
    record_snapshot(db, cache, user_id)
    return trade


def get_portfolio(db: Database, cache: PriceCache, user_id: str = USER_ID) -> dict:
    """The GET /api/portfolio shape. An unpriced position is valued at avg_cost (P&L 0)."""
    with db.connect() as conn:
        cash = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?",
                            (user_id,)).fetchone()["cash_balance"]
        rows = conn.execute("SELECT ticker, quantity, avg_cost FROM positions WHERE user_id = ? "
                            "ORDER BY ticker", (user_id,)).fetchall()
    positions = []
    for r in rows:
        price = cache.get_price(r["ticker"])
        current = price if price is not None else r["avg_cost"]
        market_value = r["quantity"] * current
        cost_basis = r["quantity"] * r["avg_cost"]
        pnl = market_value - cost_basis
        positions.append({
            "ticker": r["ticker"],
            "quantity": r["quantity"],
            "avg_cost": r["avg_cost"],
            "current_price": current,
            "market_value": market_value,
            "unrealized_pnl": pnl,
            "unrealized_pnl_pct": (pnl / cost_basis * 100) if cost_basis else 0.0,
        })
    positions_value = sum(p["market_value"] for p in positions)
    return {
        "cash_balance": cash,
        "positions_value": positions_value,
        "total_value": cash + positions_value,
        "unrealized_pnl": sum(p["unrealized_pnl"] for p in positions),
        "positions": positions,
    }


def record_snapshot(db: Database, cache: PriceCache, user_id: str = USER_ID) -> float:
    total = get_portfolio(db, cache, user_id)["total_value"]
    with db.connect() as conn:
        conn.execute("INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
                     "VALUES (?, ?, ?, ?)", (new_id(), user_id, total, now_iso()))
    return total


def get_history(db: Database, user_id: str = USER_ID) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT total_value, recorded_at FROM portfolio_snapshots "
                            "WHERE user_id = ? ORDER BY recorded_at, rowid", (user_id,)).fetchall()
    return [{"total_value": r["total_value"], "recorded_at": r["recorded_at"]} for r in rows]


async def snapshot_loop(db: Database, cache: PriceCache, interval: float = SNAPSHOT_INTERVAL) -> None:
    """Record a snapshot immediately, then every `interval` seconds. A failure is logged
    and the loop carries on."""
    while True:
        try:
            record_snapshot(db, cache)
        except Exception:
            log.exception("Portfolio snapshot failed")
        await asyncio.sleep(interval)
