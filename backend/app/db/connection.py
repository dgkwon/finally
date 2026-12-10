"""SQLite connection, path resolution, lazy init + seed, and transactions."""
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]   # backend/app/db/connection.py -> project root
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

DEFAULT_USER = "default"
DEFAULT_CASH = 10000.0
DEFAULT_WATCHLIST = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def now_iso() -> str:
    """ISO 8601 UTC with microseconds and a Z suffix, so string order is time order."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def new_id() -> str:
    return str(uuid.uuid4())


def get_db_path() -> Path:
    """DB_PATH env var if set and non-empty, else <project root>/db/finally.db. Creates the parent dir."""
    raw = os.environ.get("DB_PATH", "").strip()
    path = Path(raw) if raw else PROJECT_ROOT / "db" / "finally.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect(path: Path | None = None) -> sqlite3.Connection:
    """Autocommit connection (explicit transactions only), Row factory, WAL, 5 s busy timeout."""
    path = Path(path) if path is not None else get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT; ROLLBACK and re-raise on any error."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def init_db(path: Path | None = None) -> None:
    """Create any missing tables, then seed the default user and watchlist if they are empty.
    Safe to call on every startup."""
    conn = connect(path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        with transaction(conn):
            if conn.execute("SELECT COUNT(*) FROM users_profile").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
                    (DEFAULT_USER, DEFAULT_CASH, now_iso()),
                )
            if conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] == 0:
                for ticker in DEFAULT_WATCHLIST:
                    conn.execute(
                        "INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
                        (new_id(), DEFAULT_USER, ticker, now_iso()),
                    )
    finally:
        conn.close()
