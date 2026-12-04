"""Thin async client for the Massive REST endpoints FinAlly uses (MASSIVE_API.md §7.1).
Pure functions over httpx; no state, no cache. HTTP errors propagate as httpx exceptions."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

BASE_URL = "https://api.massive.com"
SNAPSHOT_PATH = "/v2/snapshot/locale/us/markets/stocks/tickers"
GROUPED_PATH = "/v2/aggs/grouped/locale/us/market/stocks/{day}"
MARKET_TZ = ZoneInfo("America/New_York")   # needs the `tzdata` package on slim images


def make_client(api_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {api_key}"},   # header, not ?apiKey=, so the key stays out of logs
        timeout=10.0,
        transport=transport,
    )


def _items(resp: httpx.Response, key: str) -> list[dict]:
    """The list under `key` in a JSON object reply, keeping only dict items.
    Raises ValueError for a reply of the wrong shape (bad JSON is already a ValueError),
    so callers can treat every malformed answer the same way."""
    body = resp.json()
    if not isinstance(body, dict):
        raise ValueError(f"unexpected Massive reply: {type(body).__name__}, not an object")
    items = body.get(key) or []
    if not isinstance(items, list):
        raise ValueError(f"unexpected Massive reply: {key!r} is {type(items).__name__}, not a list")
    return [item for item in items if isinstance(item, dict)]


# ---------- snapshot mode (Starter plan and above) ----------

async def fetch_snapshots(client: httpx.AsyncClient, tickers: list[str]) -> dict[str, dict]:
    """One call for all tickers. {ticker: raw snapshot}; unknown tickers are simply absent.
    Never call with an empty list: an empty `tickers` param returns the whole market."""
    if not tickers:
        raise ValueError("fetch_snapshots needs at least one ticker")
    resp = await client.get(SNAPSHOT_PATH, params={"tickers": ",".join(tickers)})
    resp.raise_for_status()
    return {t["ticker"]: t for t in _items(resp, "tickers") if isinstance(t.get("ticker"), str)}


def positive(value) -> float | None:
    """value as a float if it is a number > 0, else None (missing, zero, or junk)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _field(snap: dict, obj: str, key: str):
    """snap[obj][key], or None when either level is missing or not an object."""
    inner = snap.get(obj)
    return inner.get(key) if isinstance(inner, dict) else None


def current_price(snap: dict) -> float | None:
    """lastTrade -> minute bar -> day bar -> previous close; first value present and > 0.
    Zeros appear right after the overnight reset, so 0 counts as missing."""
    for obj, key in (("lastTrade", "p"), ("min", "c"), ("day", "c"), ("prevDay", "c")):
        if (v := positive(_field(snap, obj, key))) is not None:
            return v
    return None


def previous_close(snap: dict) -> float | None:
    return positive(_field(snap, "prevDay", "c"))


# ---------- end-of-day mode (free Basic plan) ----------

async def fetch_grouped_daily(client: httpx.AsyncClient, day: date) -> dict[str, dict]:
    """Every US stock's daily bar for one date, in one call. {} when there was no session
    (holiday) or the plan cannot see that date yet (403)."""
    resp = await client.get(GROUPED_PATH.format(day=day.isoformat()), params={"adjusted": "true"})
    if resp.status_code == 403:
        return {}
    resp.raise_for_status()
    return {bar["T"]: bar for bar in _items(resp, "results") if isinstance(bar.get("T"), str)}


def market_today() -> date:
    return datetime.now(MARKET_TZ).date()


def previous_weekday(d: date) -> date:
    """The closest Mon-Fri strictly before d (holidays are discovered by an empty result)."""
    d -= timedelta(days=1)
    while d.weekday() >= 5:   # 5 = Saturday, 6 = Sunday
        d -= timedelta(days=1)
    return d


async def latest_session(client: httpx.AsyncClient, before: date, max_calls: int = 5) -> tuple[date, dict[str, dict]]:
    """The newest trading day strictly before `before` that has data. Weekends cost no
    calls; each holiday costs one. Raises LookupError if nothing is found in max_calls."""
    d = before
    for _ in range(max_calls):
        d = previous_weekday(d)
        if bars := await fetch_grouped_daily(client, d):
            return d, bars
    raise LookupError(f"no end-of-day data in the {max_calls} weekdays before {before}")
