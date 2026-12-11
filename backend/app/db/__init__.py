"""SQLite access: lazy schema creation + seed (PLAN.md §7), connections and transactions."""
import logging
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "db" / "finally.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

USER_ID = "default"
STARTING_CASH = 10000.0
DEFAULT_WATCHLIST = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def now_iso() -> str:
    """ISO 8601 UTC with a 'Z' suffix and microseconds, so it sorts lexically in time order."""
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def new_id() -> str:
    return str(uuid.uuid4())


def resolve_db_path() -> Path:
    """DB_PATH from the environment (empty means unset), else <project root>/db/finally.db."""
    raw = os.getenv("DB_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_DB_PATH


class Database:
    """Opens a short-lived connection per unit of work. Autocommit mode, so transactions
    are explicit: use `transaction()` for anything that must be atomic."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._open()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """BEGIN IMMEDIATE takes the write lock up front, so a read-check-write sequence
        (e.g. cash check then debit) cannot interleave with another writer."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def init(self) -> None:
        """Create the file, tables and seed data if missing. Safe to run on every start:
        seeding happens only when the user profile row doesn't exist yet."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        with self.transaction() as conn:
            if conn.execute("SELECT 1 FROM users_profile WHERE id = ?", (USER_ID,)).fetchone():
                return
            ts = now_iso()
            conn.execute(
                "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
                (USER_ID, STARTING_CASH, ts),
            )
            conn.executemany(
                "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
                [(new_id(), USER_ID, t, ts) for t in DEFAULT_WATCHLIST],
            )
            log.info("Seeded new database at %s", self.path)

    def priced_tickers(self, user_id: str = USER_ID) -> list[str]:
        """Watchlist ∪ open positions: the set the market source must price (PLAN.md §6)."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT ticker FROM watchlist WHERE user_id = ? "
                "UNION SELECT ticker FROM positions WHERE user_id = ?",
                (user_id, user_id),
            ).fetchall()
        return sorted(r["ticker"] for r in rows)
