"""SQLite persistence layer (stdlib sqlite3, synchronous). See planning/TEAM.md for the interface."""
from app.db.connection import (
    DEFAULT_CASH,
    DEFAULT_USER,
    DEFAULT_WATCHLIST,
    connect,
    get_db_path,
    init_db,
    now_iso,
    transaction,
)
from app.db.repository import (
    add_watchlist,
    delete_position,
    get_cash,
    get_position,
    get_watchlist_entry,
    insert_chat_message,
    insert_snapshot,
    insert_trade,
    list_chat_messages,
    list_positions,
    list_snapshots,
    list_watchlist,
    priced_tickers,
    remove_watchlist,
    set_cash,
    upsert_position,
)

__all__ = [
    "DEFAULT_CASH", "DEFAULT_USER", "DEFAULT_WATCHLIST",
    "connect", "get_db_path", "init_db", "now_iso", "transaction",
    "add_watchlist", "delete_position", "get_cash", "get_position", "get_watchlist_entry",
    "insert_chat_message", "insert_snapshot", "insert_trade", "list_chat_messages",
    "list_positions", "list_snapshots", "list_watchlist", "priced_tickers",
    "remove_watchlist", "set_cash", "upsert_position",
]
