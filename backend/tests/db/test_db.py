"""Unit tests for app.db. Every test uses its own tmp_path database."""
import re
import sqlite3
from pathlib import Path

import pytest

from app import db

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    db.init_db(path)
    return path


@pytest.fixture
def conn(db_path: Path):
    c = db.connect(db_path)
    yield c
    c.close()


# --- path, connection, init -------------------------------------------------

def test_get_db_path_uses_env(tmp_path, monkeypatch):
    target = tmp_path / "nested" / "dir" / "x.db"
    monkeypatch.setenv("DB_PATH", str(target))
    assert db.get_db_path() == target
    assert target.parent.is_dir()


def test_get_db_path_default_is_project_root_db(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    path = db.get_db_path()
    assert path.name == "finally.db"
    assert path.parent.name == "db"
    assert (path.parent.parent / "backend" / "pyproject.toml").is_file()


def test_get_db_path_empty_env_uses_default(monkeypatch):
    monkeypatch.setenv("DB_PATH", "  ")
    assert db.get_db_path().name == "finally.db"


def test_connect_settings(conn):
    assert conn.row_factory is sqlite3.Row
    assert conn.isolation_level is None
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


def test_schema_creates_all_tables(conn):
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users_profile", "watchlist", "positions", "trades",
            "portfolio_snapshots", "chat_messages"} <= names


def test_user_id_defaults_to_default(conn):
    conn.execute("INSERT INTO trades (id, ticker, side, quantity, price, executed_at) "
                 "VALUES ('t1', 'AAPL', 'buy', 1, 1, 'x')")
    assert conn.execute("SELECT user_id FROM trades WHERE id='t1'").fetchone()[0] == "default"


def test_unique_constraints(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO watchlist (id, ticker, added_at) VALUES ('w-dup', 'AAPL', 'x')")
    db.upsert_position(conn, "AAPL", 1, 1)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO positions (id, ticker, quantity, avg_cost, updated_at) "
                     "VALUES ('p-dup', 'AAPL', 1, 1, 'x')")


def test_seed(conn):
    assert db.get_cash(conn) == 10000.0
    tickers = [w["ticker"] for w in db.list_watchlist(conn)]
    assert tickers == ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]
    assert db.list_positions(conn) == []
    assert db.list_snapshots(conn) == []
    assert db.list_chat_messages(conn, 100) == []


def test_init_is_idempotent_and_keeps_data(db_path):
    c = db.connect(db_path)
    db.set_cash(c, 123.0)
    db.remove_watchlist(c, "AAPL")
    db.add_watchlist(c, "PYPL")
    c.close()

    db.init_db(db_path)
    db.init_db(db_path)

    c = db.connect(db_path)
    assert db.get_cash(c) == 123.0
    tickers = [w["ticker"] for w in db.list_watchlist(c)]
    assert "AAPL" not in tickers and tickers[-1] == "PYPL" and len(tickers) == 10
    assert c.execute("SELECT COUNT(*) FROM users_profile").fetchone()[0] == 1
    c.close()


def test_init_recreates_missing_tables(db_path):
    c = db.connect(db_path)
    c.execute("DROP TABLE chat_messages")
    c.close()
    db.init_db(db_path)
    c = db.connect(db_path)
    assert db.list_chat_messages(c, 10) == []
    c.close()


def test_init_uses_db_path_env(tmp_path, monkeypatch):
    target = tmp_path / "env" / "finally.db"
    monkeypatch.setenv("DB_PATH", str(target))
    db.init_db()
    assert target.is_file()
    c = db.connect()
    assert db.get_cash(c) == 10000.0
    c.close()


# --- transaction ------------------------------------------------------------

def test_transaction_commits(conn):
    with db.transaction(conn):
        db.set_cash(conn, 500.0)
    assert db.get_cash(conn) == 500.0


def test_transaction_rolls_back_on_error(conn):
    with pytest.raises(RuntimeError):
        with db.transaction(conn):
            db.set_cash(conn, 1.0)
            db.upsert_position(conn, "AAPL", 5, 100)
            db.insert_trade(conn, "AAPL", "buy", 5, 100)
            raise RuntimeError("boom")
    assert db.get_cash(conn) == 10000.0
    assert db.get_position(conn, "AAPL") is None
    assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    assert not conn.in_transaction


def test_transaction_is_immediate_write_lock(db_path):
    a = db.connect(db_path)
    b = sqlite3.connect(db_path, timeout=0.05, isolation_level=None)
    with db.transaction(a):
        with pytest.raises(sqlite3.OperationalError):
            b.execute("BEGIN IMMEDIATE")
    a.close()
    b.close()


# --- cash, positions, trades -----------------------------------------------

def test_set_and_get_cash(conn):
    db.set_cash(conn, 8095.123456789)
    assert db.get_cash(conn) == 8095.123456789


def test_positions_upsert_get_list_delete(conn):
    db.upsert_position(conn, "MSFT", 2.5, 400.0)
    db.upsert_position(conn, "AAPL", 10, 190.5)
    pos = db.get_position(conn, "AAPL")
    assert pos["ticker"] == "AAPL" and pos["quantity"] == 10.0 and pos["avg_cost"] == 190.5
    assert TS_RE.match(pos["updated_at"])
    first_id = conn.execute("SELECT id FROM positions WHERE ticker='AAPL'").fetchone()[0]

    db.upsert_position(conn, "AAPL", 15, 191.0)
    pos = db.get_position(conn, "AAPL")
    assert pos["quantity"] == 15.0 and pos["avg_cost"] == 191.0
    assert conn.execute("SELECT id FROM positions WHERE ticker='AAPL'").fetchone()[0] == first_id
    assert [p["ticker"] for p in db.list_positions(conn)] == ["AAPL", "MSFT"]

    db.delete_position(conn, "AAPL")
    assert db.get_position(conn, "AAPL") is None
    assert [p["ticker"] for p in db.list_positions(conn)] == ["MSFT"]
    db.delete_position(conn, "AAPL")   # deleting a missing row is a no-op


def test_insert_trade(conn):
    t = db.insert_trade(conn, "AAPL", "buy", 10, 190.5)
    assert set(t) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert t["ticker"] == "AAPL" and t["side"] == "buy" and t["quantity"] == 10.0 and t["price"] == 190.5
    assert TS_RE.match(t["executed_at"])
    row = conn.execute("SELECT * FROM trades WHERE id = ?", (t["id"],)).fetchone()
    assert row["user_id"] == "default" and row["price"] == 190.5


# --- watchlist --------------------------------------------------------------

def test_watchlist_add_is_idempotent_and_ordered(conn):
    entry = db.add_watchlist(conn, "PYPL")
    assert entry["ticker"] == "PYPL" and TS_RE.match(entry["added_at"])
    again = db.add_watchlist(conn, "PYPL")
    assert again == entry
    db.add_watchlist(conn, "BRK.B")
    tickers = [w["ticker"] for w in db.list_watchlist(conn)]
    assert tickers[-2:] == ["PYPL", "BRK.B"] and tickers.count("PYPL") == 1


def test_watchlist_order_ties_broken_by_insertion(conn):
    conn.execute("DELETE FROM watchlist")
    for t in ["ZZZ", "AAA", "MMM"]:
        conn.execute("INSERT INTO watchlist (id, ticker, added_at) VALUES (?, ?, 'same')", (t, t))
    assert [w["ticker"] for w in db.list_watchlist(conn)] == ["ZZZ", "AAA", "MMM"]


def test_get_watchlist_entry(conn):
    assert db.get_watchlist_entry(conn, "AAPL")["ticker"] == "AAPL"
    assert db.get_watchlist_entry(conn, "PYPL") is None


def test_remove_watchlist_returns_bool(conn):
    assert db.remove_watchlist(conn, "AAPL") is True
    assert db.remove_watchlist(conn, "AAPL") is False
    assert db.get_watchlist_entry(conn, "AAPL") is None


def test_priced_tickers_is_union(conn):
    db.remove_watchlist(conn, "NFLX")
    db.upsert_position(conn, "PYPL", 1, 60)
    db.upsert_position(conn, "AAPL", 1, 190)
    priced = db.priced_tickers(conn)
    assert "PYPL" in priced and "AAPL" in priced and "NFLX" not in priced
    assert len(priced) == 10   # 9 watched + PYPL; AAPL counted once


# --- snapshots --------------------------------------------------------------

def test_snapshots_oldest_first(conn):
    s1 = db.insert_snapshot(conn, 10000.0)
    s2 = db.insert_snapshot(conn, 10007.4)
    assert set(s1) == {"total_value", "recorded_at"} and TS_RE.match(s1["recorded_at"])
    assert db.list_snapshots(conn) == [s1, s2]


# --- chat messages ----------------------------------------------------------

def test_chat_message_actions_round_trip(conn):
    actions = [
        {"type": "trade", "ticker": "NVDA", "side": "buy", "quantity": 5, "status": "executed", "price": 875.2},
        {"type": "watchlist", "ticker": "PYPL", "action": "add", "status": "executed"},
    ]
    u = db.insert_chat_message(conn, "user", "Buy 5 NVDA", None)
    a = db.insert_chat_message(conn, "assistant", "Placing a buy", actions)
    e = db.insert_chat_message(conn, "assistant", "No actions", [])
    assert set(a) == {"id", "role", "content", "actions", "created_at"}
    assert u["actions"] is None and a["actions"] == actions and e["actions"] == []
    assert TS_RE.match(a["created_at"])
    assert db.list_chat_messages(conn, 10) == [u, a, e]
    raw = conn.execute("SELECT actions FROM chat_messages WHERE id = ?", (a["id"],)).fetchone()[0]
    assert isinstance(raw, str)


def test_chat_messages_last_n_oldest_first(conn):
    for i in range(25):
        db.insert_chat_message(conn, "user" if i % 2 == 0 else "assistant", f"m{i}", None)
    last = db.list_chat_messages(conn, 20)
    assert [m["content"] for m in last] == [f"m{i}" for i in range(5, 25)]
    assert len(db.list_chat_messages(conn, 100)) == 25
    assert db.list_chat_messages(conn, 0) == []


# --- user_id scoping --------------------------------------------------------

def test_user_id_keyword_scopes_rows(conn):
    db.add_watchlist(conn, "PYPL", user_id="other")
    assert [w["ticker"] for w in db.list_watchlist(conn, user_id="other")] == ["PYPL"]
    assert db.get_watchlist_entry(conn, "PYPL") is None
