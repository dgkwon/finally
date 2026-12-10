"""Repository functions. First arg is a connection; they never open or commit transactions,
so callers can group several inside db.transaction()."""
import json
import sqlite3

from app.db.connection import DEFAULT_USER, new_id, now_iso


# --- cash -------------------------------------------------------------------

def get_cash(conn: sqlite3.Connection, *, user_id: str = DEFAULT_USER) -> float:
    row = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise LookupError(f"No user profile for {user_id!r}")
    return float(row["cash_balance"])


def set_cash(conn: sqlite3.Connection, value: float, *, user_id: str = DEFAULT_USER) -> None:
    cur = conn.execute("UPDATE users_profile SET cash_balance = ? WHERE id = ?", (float(value), user_id))
    if cur.rowcount == 0:
        raise LookupError(f"No user profile for {user_id!r}")


# --- positions --------------------------------------------------------------

def _position(row: sqlite3.Row) -> dict:
    return {
        "ticker": row["ticker"],
        "quantity": float(row["quantity"]),
        "avg_cost": float(row["avg_cost"]),
        "updated_at": row["updated_at"],
    }


def list_positions(conn: sqlite3.Connection, *, user_id: str = DEFAULT_USER) -> list[dict]:
    rows = conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions WHERE user_id = ? ORDER BY ticker",
        (user_id,),
    ).fetchall()
    return [_position(r) for r in rows]


def get_position(conn: sqlite3.Connection, ticker: str, *, user_id: str = DEFAULT_USER) -> dict | None:
    row = conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()
    return _position(row) if row else None


def upsert_position(conn: sqlite3.Connection, ticker: str, quantity: float, avg_cost: float,
                    *, user_id: str = DEFAULT_USER) -> None:
    conn.execute(
        """INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT (user_id, ticker) DO UPDATE SET
               quantity = excluded.quantity,
               avg_cost = excluded.avg_cost,
               updated_at = excluded.updated_at""",
        (new_id(), user_id, ticker, float(quantity), float(avg_cost), now_iso()),
    )


def delete_position(conn: sqlite3.Connection, ticker: str, *, user_id: str = DEFAULT_USER) -> None:
    conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker))


# --- trades -----------------------------------------------------------------

def insert_trade(conn: sqlite3.Connection, ticker: str, side: str, quantity: float, price: float,
                 *, user_id: str = DEFAULT_USER) -> dict:
    trade = {
        "id": new_id(),
        "ticker": ticker,
        "side": side,
        "quantity": float(quantity),
        "price": float(price),
        "executed_at": now_iso(),
    }
    conn.execute(
        """INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (trade["id"], user_id, ticker, side, trade["quantity"], trade["price"], trade["executed_at"]),
    )
    return trade


# --- watchlist --------------------------------------------------------------

def list_watchlist(conn: sqlite3.Connection, *, user_id: str = DEFAULT_USER) -> list[dict]:
    rows = conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? ORDER BY added_at, rowid",
        (user_id,),
    ).fetchall()
    return [{"ticker": r["ticker"], "added_at": r["added_at"]} for r in rows]


def get_watchlist_entry(conn: sqlite3.Connection, ticker: str, *, user_id: str = DEFAULT_USER) -> dict | None:
    row = conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker)
    ).fetchone()
    return {"ticker": row["ticker"], "added_at": row["added_at"]} if row else None


def add_watchlist(conn: sqlite3.Connection, ticker: str, *, user_id: str = DEFAULT_USER) -> dict:
    """Idempotent: if the ticker is already watched, returns the existing entry unchanged."""
    conn.execute(
        """INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)
           ON CONFLICT (user_id, ticker) DO NOTHING""",
        (new_id(), user_id, ticker, now_iso()),
    )
    entry = get_watchlist_entry(conn, ticker, user_id=user_id)
    assert entry is not None
    return entry


def remove_watchlist(conn: sqlite3.Connection, ticker: str, *, user_id: str = DEFAULT_USER) -> bool:
    cur = conn.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker))
    return cur.rowcount > 0


def priced_tickers(conn: sqlite3.Connection, *, user_id: str = DEFAULT_USER) -> set[str]:
    """Watchlist ∪ open positions (PLAN.md §6)."""
    rows = conn.execute(
        """SELECT ticker FROM watchlist WHERE user_id = ?
           UNION SELECT ticker FROM positions WHERE user_id = ?""",
        (user_id, user_id),
    ).fetchall()
    return {r["ticker"] for r in rows}


# --- portfolio snapshots ----------------------------------------------------

def insert_snapshot(conn: sqlite3.Connection, total_value: float, *, user_id: str = DEFAULT_USER) -> dict:
    snap = {"total_value": float(total_value), "recorded_at": now_iso()}
    conn.execute(
        "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) VALUES (?, ?, ?, ?)",
        (new_id(), user_id, snap["total_value"], snap["recorded_at"]),
    )
    return snap


def list_snapshots(conn: sqlite3.Connection, *, user_id: str = DEFAULT_USER) -> list[dict]:
    rows = conn.execute(
        """SELECT total_value, recorded_at FROM portfolio_snapshots
           WHERE user_id = ? ORDER BY recorded_at, rowid""",
        (user_id,),
    ).fetchall()
    return [{"total_value": float(r["total_value"]), "recorded_at": r["recorded_at"]} for r in rows]


# --- chat messages ----------------------------------------------------------

def _chat(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "actions": json.loads(row["actions"]) if row["actions"] is not None else None,
        "created_at": row["created_at"],
    }


def insert_chat_message(conn: sqlite3.Connection, role: str, content: str, actions: list | None,
                        *, user_id: str = DEFAULT_USER) -> dict:
    msg_id, created_at = new_id(), now_iso()
    actions_json = json.dumps(actions) if actions is not None else None
    conn.execute(
        """INSERT INTO chat_messages (id, user_id, role, content, actions, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (msg_id, user_id, role, content, actions_json, created_at),
    )
    return {
        "id": msg_id,
        "role": role,
        "content": content,
        "actions": json.loads(actions_json) if actions_json is not None else None,
        "created_at": created_at,
    }


def list_chat_messages(conn: sqlite3.Connection, limit: int, *, user_id: str = DEFAULT_USER) -> list[dict]:
    """The last `limit` messages, oldest first."""
    rows = conn.execute(
        """SELECT id, role, content, actions, created_at FROM chat_messages
           WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?""",
        (user_id, max(int(limit), 0)),
    ).fetchall()
    return [_chat(r) for r in reversed(rows)]
