# FinAlly — Agent Team Contract

`PLAN.md` is the product spec; its Section 8 is the frontend↔backend contract. This file adds what
PLAN.md leaves open: **who owns which files**, the **internal Python interfaces** between the DB,
API and LLM layers, and the **`data-testid` contract** the E2E tests rely on. Where this file and
PLAN.md disagree, PLAN.md wins, except for the one deliberate deviation noted under Database.

## Team and ownership

| Member (agent name) | Owns (only this member edits these) |
| --- | --- |
| `db-engineer` | `backend/app/db/**`, `backend/tests/db/**` |
| `backend-engineer` | `backend/app/main.py`, `backend/app/services/**`, `backend/app/api/**`, `backend/tests/conftest.py`, `backend/tests/api/**`, `backend/tests/services/**` |
| `llm-engineer` | `backend/app/chat/**`, `backend/tests/chat/**`; adds `litellm` to `backend/pyproject.toml` |
| `frontend-engineer` | `frontend/**` |
| `devops-engineer` | `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `scripts/**`, `db/.gitkeep`, root `.gitignore` additions |
| `integration-tester` | `test/**` (Playwright project, `docker-compose.test.yml`) |

`backend/app/market/**` is finished; nobody changes it without a reason reported to the lead.

**Rules for everyone**

- Edit only files you own. If you need a change in someone else's file, `SendMessage` the owner with
  the exact request. Bugs found by the integration tester go to the owner the same way.
- Do **not** commit, push or switch branches. The lead commits when the team is done.
- Change dependencies only with `uv add` (backend) or `npm install` (frontend), never by hand-editing lockfiles.
- Unit tests live with the code you own and must pass before you report done:
  backend `cd backend && uv run pytest`, frontend `cd frontend && npm test`.
- When your part is usable, message `integration-tester` and the lead with what is ready and how to run it.
- If an interface below turns out to be wrong, agree the change with the other side by message and
  update this file in the same step.

## Backend layout

```
backend/app/
  main.py            backend-engineer  lifespan, router registration, static mount (last)
  market/            done              PriceCache, MarketDataSource, stream_router, normalize_ticker
  db/                db-engineer       schema.sql, connection, init+seed, repository functions
  services/          backend-engineer  errors.py, portfolio.py (trade rules), watchlist.py, snapshots.py
  api/               backend-engineer  portfolio.py, watchlist.py routers (thin: call services)
  chat/              llm-engineer      llm.py, mock.py, prompt.py, service.py, router.py
```

### Database (`app.db`) — `db-engineer`

**Deviation from PLAN.md §4:** the DB code is the package `backend/app/db/`, not `backend/db/`. In the
container the app lives at `/app` and the data volume is mounted at `/app/db`, which would hide a
top-level `db` package.

Stdlib `sqlite3`, synchronous (calls are short and local). Everything below is exported from `app.db`.

```python
def get_db_path() -> Path            # DB_PATH env, else <project root>/db/finally.db; creates parent dir
def init_db(path: Path | None = None) -> None   # create tables if missing, seed if empty; idempotent
def connect(path: Path | None = None) -> sqlite3.Connection
    # row_factory=sqlite3.Row, isolation_level=None (autocommit; explicit transactions only),
    # PRAGMA journal_mode=WAL, busy_timeout=5000. Path defaults to get_db_path().
@contextmanager
def transaction(conn) -> Iterator[sqlite3.Connection]   # BEGIN IMMEDIATE … COMMIT, ROLLBACK on error

DEFAULT_USER = "default"
# Repository functions: first arg conn, keyword user_id=DEFAULT_USER. They never commit or
# open transactions themselves, so callers can group them inside transaction().
get_cash(conn) -> float
set_cash(conn, value: float) -> None
list_positions(conn) -> list[dict]            # {ticker, quantity, avg_cost, updated_at}, ordered by ticker
get_position(conn, ticker) -> dict | None
upsert_position(conn, ticker, quantity, avg_cost) -> None
delete_position(conn, ticker) -> None
insert_trade(conn, ticker, side, quantity, price) -> dict   # {id, ticker, side, quantity, price, executed_at}
list_watchlist(conn) -> list[dict]            # {ticker, added_at}, ordered by added_at, then rowid
get_watchlist_entry(conn, ticker) -> dict | None
add_watchlist(conn, ticker) -> dict           # idempotent: returns the existing row if present
remove_watchlist(conn, ticker) -> bool        # False if it was not there
priced_tickers(conn) -> set[str]              # watchlist ∪ positions
insert_snapshot(conn, total_value) -> dict    # {total_value, recorded_at}
list_snapshots(conn) -> list[dict]            # oldest first, all rows
insert_chat_message(conn, role, content, actions: list | None) -> dict
    # {id, role, content, actions (parsed list or None), created_at}
list_chat_messages(conn, limit: int) -> list[dict]   # the LAST `limit` messages, oldest first
```

- Timestamps: ISO 8601 UTC with microseconds and a `Z` suffix (`2026-12-09T14:00:00.123456Z`), so
  string order is time order. IDs: `str(uuid.uuid4())`.
- Seed: one `users_profile` row (`default`, 10000.0) and the ten default watchlist tickers in PLAN order.
- Tests use a temporary file per test (`tmp_path`), never the real `db/finally.db`.

### Services (`app.services`) — `backend-engineer`

Used by both the REST routers and the chat service, so manual and LLM actions share one code path.

```python
class ServiceError(Exception):        # app.services.errors
    status_code: int                  # 400 or 404
    detail: str                       # exact PLAN.md strings, e.g. "Insufficient shares: hold 2"

def get_portfolio(cache) -> dict                                      # §8 GET /api/portfolio shape
async def execute_trade(ticker: str, quantity: float, side: str, *, cache, market) -> dict
    # PLAN §7 Trade Rules in the stated check order, inside db.transaction(); returns the §8 `trade`
    # object; records a snapshot afterwards; if a sell closes a position that is not on the
    # watchlist, calls market.remove_ticker(). Raises ServiceError(400, ...).
def list_watchlist(cache) -> list[dict]                               # §8 GET /api/watchlist items
async def add_watchlist_ticker(ticker: str, *, cache, market) -> dict
    # normalise (InvalidTickerError -> 400), market.add_ticker() BEFORE the DB insert
    # (UnknownTickerError -> 400 "Invalid ticker: X", MarketDataUnavailableError -> 400
    # "No price available for X"), then db.add_watchlist; returns the §8 entry. Idempotent.
async def remove_watchlist_ticker(ticker: str, *, cache, market) -> None
    # ServiceError(404, "X is not on the watchlist") if absent; drops X from market if not held.
def record_snapshot(cache) -> dict
async def snapshot_loop(cache, interval: float = 30.0) -> None
```

`cache` is the `PriceCache`, `market` the `MarketDataSource`, both on `app.state`.

### Chat (`app.chat`) — `llm-engineer`

```python
router: APIRouter                     # app.chat.router — POST /api/chat, GET /api/chat/history
async def handle_chat(message: str, *, cache, market) -> dict      # §8 /api/chat response
def chat_history(limit: int = 100) -> list[dict]
AI_UNAVAILABLE_PREFIX = "AI assistant unavailable"
```

The routers read `cache`/`market` from `request.app.state`. Actions run through
`app.services.add_watchlist_ticker` / `remove_watchlist_ticker` / `execute_trade`, catching
`ServiceError` (and `InvalidTickerError`) into `{"status": "failed", "error": e.detail}`.
`backend-engineer` includes `app.chat.router` in `main.py`. Use the `cerebras` skill
(LiteLLM → OpenRouter, `openrouter/openai/gpt-oss-120b`, Cerebras provider) but with async
`litellm.acompletion(..., timeout=30)` as PLAN §9 requires.

### Static files

`main.py` mounts `StaticFiles(directory=<backend>/static, html=True)` at `/` **last**, only if that
directory exists (local dev runs without it). The Dockerfile copies the Next.js export (`frontend/out`)
to `/app/static`, where `/app` is the backend directory.

## Frontend `data-testid` contract — `frontend-engineer` ⇄ `integration-tester`

Numbers that tests read also carry a raw `data-value` attribute (unformatted number).

| Element | `data-testid` | Extra attributes |
| --- | --- | --- |
| Header total value | `total-value` | `data-value` |
| Header cash | `cash-balance` | `data-value` |
| Connection dot | `connection-status` | `data-status="connected\|reconnecting\|disconnected"` |
| Watchlist panel | `watchlist` | |
| Watchlist row | `watchlist-row-{TICKER}` | |
| Row price | `price-{TICKER}` | `data-value` |
| Row change % | `change-{TICKER}` | `data-value` |
| Row remove button | `watchlist-remove-{TICKER}` | |
| Add ticker input / button | `watchlist-add-input` / `watchlist-add-button` | |
| Watchlist error | `watchlist-error` | |
| Main chart | `main-chart` | `data-ticker` |
| Trade bar inputs | `trade-ticker`, `trade-quantity` | |
| Trade buttons | `trade-buy`, `trade-sell` | |
| Trade error | `trade-error` | |
| Positions table | `positions-table` | |
| Position row | `position-row-{TICKER}` | |
| Position quantity | `position-qty-{TICKER}` | `data-value` |
| Heatmap | `heatmap` | |
| Heatmap tile | `heatmap-tile-{TICKER}` | `data-pnl="profit\|loss\|flat"` |
| P&L chart | `pnl-chart` | `data-points` (number of points plotted) |
| Chat panel | `chat-panel` | |
| Chat input / send | `chat-input` / `chat-send` | |
| Chat message | `chat-message` | `data-role="user\|assistant"` |
| Chat loading indicator | `chat-loading` | |
| Chat action result | `chat-action` | `data-status="executed\|failed"`; text includes the `error` on failure |

## E2E run

`test/docker-compose.test.yml` builds the root `Dockerfile` (app, `LLM_MOCK=true`, `/app/db` on tmpfs)
and runs a Playwright container against `http://finally-app:8000` (not `app`: `.app` is an HSTS-preloaded TLD, so Chromium would force https) with `workers: 1`.
Run: `docker compose -f test/docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from playwright`,
then `docker compose -f test/docker-compose.test.yml down -v`.
