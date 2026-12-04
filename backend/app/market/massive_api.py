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


# ---------- snapshot mode (Starter plan and above) ----------

async def fetch_snapshots(client: httpx.AsyncClient, tickers: list[str]) -> dict[str, dict]:
    """One call for all tickers. {ticker: raw snapshot}; unknown tickers are simply absent.
    Never call with an empty list: an empty `tickers` param returns the whole market."""
    if not tickers:
        raise ValueError("fetch_snapshots needs at least one ticker")
    resp = await client.get(SNAPSHOT_PATH, params={"tickers": ",".join(tickers)})
    resp.raise_for_status()
    return {t["ticker"]: t for t in resp.json().get("tickers") or [] if "ticker" in t}


def _positive(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def current_price(snap: dict) -> float | None:
    """lastTrade -> minute bar -> day bar -> previous close; first value present and > 0.
    Zeros appear right after the overnight reset, so 0 counts as missing."""
    for value in (
        (snap.get("lastTrade") or {}).get("p"),
        (snap.get("min") or {}).get("c"),
        (snap.get("day") or {}).get("c"),
        (snap.get("prevDay") or {}).get("c"),
    ):
        if (v := _positive(value)) is not None:
            return v
    return None


def previous_close(snap: dict) -> float | None:
    return _positive((snap.get("prevDay") or {}).get("c"))


# ---------- end-of-day mode (free Basic plan) ----------

async def fetch_grouped_daily(client: httpx.AsyncClient, day: date) -> dict[str, dict]:
    """Every US stock's daily bar for one date, in one call. {} when there was no session
    (holiday) or the plan cannot see that date yet (403)."""
    resp = await client.get(GROUPED_PATH.format(day=day.isoformat()), params={"adjusted": "true"})
    if resp.status_code == 403:
        return {}
    resp.raise_for_status()
    return {bar["T"]: bar for bar in resp.json().get("results") or [] if "T" in bar}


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
