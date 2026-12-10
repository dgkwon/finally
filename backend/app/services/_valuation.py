"""Portfolio valuation shared by get_portfolio and the snapshot recorder."""
import sqlite3

from app import db
from app.market import PriceCache


def build_portfolio(conn: sqlite3.Connection, cache: PriceCache) -> dict:
    """The PLAN §8 GET /api/portfolio shape. Unpriced positions fall back to avg_cost."""
    cash = db.get_cash(conn)
    positions = []
    for pos in db.list_positions(conn):
        qty, avg = pos["quantity"], pos["avg_cost"]
        price = cache.get_price(pos["ticker"])
        if price is None:
            price = avg
        cost_basis = qty * avg
        market_value = qty * price
        pnl = market_value - cost_basis
        positions.append({
            "ticker": pos["ticker"],
            "quantity": qty,
            "avg_cost": avg,
            "current_price": price,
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
