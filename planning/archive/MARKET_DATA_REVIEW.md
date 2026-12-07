# Market Data Backend: Code Review

Reviewed 2026-12-04. Scope: everything in `backend/` (the `app/market/` package, `app/main.py`, `pyproject.toml`, and `tests/market/`), checked against PLAN.md §6 and §8, `MARKET_DATA_DESIGN.md`, `MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md` and `MASSIVE_API.md`.

## 1. Verdict

**Approve.** *Update 2026-12-04: both medium findings (M1, M2) are fixed; the suite is now 95 tests, all passing.* The simulator path, the cache, the SSE stream and the interface are correct, match the contract, and are well tested. Simulator mode, which is the default and what the demo and E2E tests use, has no outstanding defects. Every finding below that matters is in `MassiveSource`, the stretch goal, and none of them affects the default configuration.

| Severity | Count | Where |
| -------- | ----- | ----- |
| High     | 0     |       |
| Medium   | 2     | `massive.py` (EOD startup retry; parse errors reach the route as a 500). **Both fixed** |
| Low      | 9     | lifecycle guards, config validation, logging, docstrings |
| Docs     | 4     | missing summary file, stale cross-references |

## 2. Test results

| Run | Result |
| --- | ------ |
| `pytest -v` (backend venv, Python 3.12.13, pytest 9.2, pytest-asyncio 1.5) | **83 passed** in ~3 s |
| Same suite repeated 8 more times | 83 passed every time, no flakes |
| Live: `uvicorn app.main:app` with no `MASSIVE_API_KEY` | Startup logs `Market data: simulator (10 tickers)`; `GET /api/health` → `{"status":"ok"}` |
| Live: `curl -N /api/stream/prices` for 2 s | `retry: 1000`, then 4 `data:` frames (~500 ms cadence), each with all 10 default tickers in the exact §8 shape; mixed `up`/`down`/`flat` directions, so only about a third of tickers move per tick |
| Edge-case probes (scratch script, not committed) | Confirmed findings M1, M2, L1 and L2 below |

`uv` is not on PATH in this shell, so the tests ran through `backend/.venv/Scripts/python.exe -m pytest`, which is the same environment `uv sync` built. `coverage`/`pytest-cov` is not installed, so line coverage was not measured. A manual read finds every public method and most branches exercised. The gaps are listed in Section 6.

## 3. Conformance to the specification

| Requirement (PLAN.md) | Status | Notes |
| --------------------- | ------ | ----- |
| One interface, two implementations, chosen by `MASSIVE_API_KEY` | ✅ | `factory.py`; blank or whitespace key → simulator; lazy imports |
| Priced set = watchlist ∪ positions; `add_ticker` prices before returning | ✅ | Both sources; tested in `test_conformance.py` |
| Leaving the priced set drops from cache and SSE; re-add re-seeds and resets `session_open` | ✅ | `test_source_add_remove_readd_resets_session_open` |
| Ticker regex, trim + uppercase, `Invalid ticker: XYZ` | ✅ | `tickers.py`; 17 parametrised cases |
| Unknown sim ticker: stable SHA-256 seed in $50–$300 | ✅ | `XYZ` → 80.26, `ZZZZ` → 201.25, as in the docs |
| GBM, ~500 ms ticks, ~⅓ move, correlated sectors, 2–5 % events | ✅ | Statistical tests check σ, mean, move fraction and correlations |
| Cache: only real updates change `previous_price`/`timestamp` | ✅ | `cache.update` returns False on an unchanged price |
| `session_open`: sim seed / Massive previous close | ✅ | |
| SSE: one unnamed batched `data:` event every ~500 ms, all priced tickers, §8 fields, unrounded numbers | ✅ | Verified live |
| Massive: Bearer header, async `httpx`, snapshot/EOD modes, price chain, 429 back-off to 5 min, failed poll leaves the cache unchanged | ✅ | EOD-mode 429 waits a fixed 60 s, a documented deviation (DESIGN §1.2 #5) |
| Startup order: seed before serving | ✅ (partial) | `main.py` seeds before `yield`; DB init and the snapshot task don't exist yet, so `DEFAULT_WATCHLIST` stands in for `load_priced_tickers()` (marked in a comment) |
| Errors map only to 400/404/422 | ✅ | Was ⚠️ before M2 was fixed |

## 4. Findings

### Medium

**M1. ✅ FIXED. EOD mode: a failure while loading the end-of-day data at startup leaves every ticker unpriced for a full hour.** `massive.py:126-130`, `:132`

On a free key, `start()` gets a 403 from the snapshot endpoint, switches to `eod`, and then loads D1/D0 from the grouped-daily endpoint. If that load fails (a 429, a network blip, a 5xx), `start()` logs the failure and returns with `_eod = None`. `_run()` then begins with `delay = self._interval()`, which is `EOD_REFRESH_SECONDS` (3600) whenever `mode == "eod"`. The 60 s rate-limit retry applies only to failures that happen *inside* `_run`. Confirmed by probe: `mode=eod eod_loaded=False priced=[] first_retry_delay=3600.0s`.

Impact: for an hour, every trade fails with "No price available", and `/api/portfolio` falls back to `avg_cost`. This is fairly likely on the free tier, which allows 5 calls/min and where startup already makes 3–4 calls; holiday weeks need more.

Fix: while the EOD days aren't loaded, use the short interval:

```python
def _interval(self) -> float:
    if self._mode == "eod" and self._eod is not None:
        return EOD_REFRESH_SECONDS
    return RATE_LIMIT_RETRY_SECONDS if self._mode == "eod" else self._poll
```

Also add a test: EOD + grouped 429 at `start()` → first `_run` delay ≤ 60 s.

**M2. ✅ FIXED. Malformed-but-valid JSON from Massive makes `add_ticker` raise `AttributeError`, which the watchlist route would turn into a 500.** `massive_api.py:34`, `:72`; `massive.py:111`

`add_ticker` converts `httpx.HTTPError`, `LookupError` and `ValueError` into `MarketDataUnavailableError`. A 200 response whose body is valid JSON of the wrong shape, such as a list, `null`, or a `tickers` element that isn't a dict, fails in `.get(...)` or `in` with `AttributeError`/`TypeError` instead. Confirmed by probe: `add_ticker raised AttributeError: 'list' object has no attribute 'get'`. This breaks invariant 4 (callers catch only `app.market` exceptions) and PLAN.md §8 (no 500s). The background poll is safe because `_run` catches `Exception`.

Fix: validate the shape in `massive_api.py` and raise `ValueError` for anything unexpected, so the existing handler covers it. For example: `body = resp.json(); if not isinstance(body, dict): raise ValueError(...)`, and skip any item that isn't a dict. Add a `fail_with="badshape"` case to `FakeMassive`.

### Low

**L1. Calling `start()` twice leaks a background task.** `simulator.py:167`, `massive.py:86`. The second call overwrites `self._task`. The first loop keeps running after `stop()`, so two writers tick the cache. Confirmed by probe. The app calls `start()` once, so this is latent. Fix: `if self._task is not None: raise RuntimeError("already started")`, or return early.

**L2. `MASSIVE_POLL_SECONDS=nan` or `inf` gets past the 2 s floor.** `factory.py:21-25`. `max(nan, 2.0)` returns `nan`, because comparisons with NaN are false. `nan` makes `asyncio.sleep` misbehave outside `_run`'s `try`, which kills the poll task silently. `inf` never polls. Fix: `if not math.isfinite(poll): poll = DEFAULT_POLL_SECONDS`.

**L3. Background tasks can die silently.** In both `_run` loops, `await asyncio.sleep(delay)` sits outside the `try`. Anything raised there, or a bug in the `except` branch, ends the task with no log, and prices freeze with no error anywhere. Fix: add a done-callback that logs `task.exception()` for anything other than cancellation.

**L4. A transient 403 on the very first snapshot call demotes a paid key to EOD mode for the life of the process.** `massive.py:155-159`. This is the intended detection rule (DESIGN §6.1), and recovering needs a restart. Worth one line in the operator notes, or a re-probe of snapshot access once a day.

**L5. EOD roll-over assumes no session is skipped.** `massive.py:180-186`. The hourly refresh asks only for `previous_weekday(today)`. If a weekday's grouped data never appeared during the following day (an API outage, say), the next roll makes `D0` the older stored day rather than the true previous session, and `change_pct` is computed against the wrong close for one day. Rare; accept, or call `latest_session(before=candidate)` for D0 when `candidate` isn't the weekday after `d1`.

**L6. EOD prices lag by up to a day.** `market_today()` is the ET date, and the refresh looks only at dates strictly before it, so a session's close is first used after midnight ET even when Massive published it that evening. This follows the design ("start at yesterday") and avoids a 403 for "today" on the free tier, but the trade-off should be stated in DESIGN §6.4.

**L7. `tickers()` means different things in the two sources.** The `base.py` docstring says "the current priced set" (cache keys). `MassiveSource.tickers()` returns `_wanted`, which can include tickers that aren't priced yet after a startup failure (DESIGN §1.2 #2). Both are reasonable, but the ABC docstring should say "the tickers this source is responsible for pricing (may include ones not yet in the cache)".

**L8. A failure log line every poll during an outage.** `_log_failure` throttles only 401. A network outage logs a WARNING every 15 s, about 240 an hour. Consider logging the first failure and the recovery, and DEBUG in between.

**L9. Small things.**
- `MassiveSource.stop()` closes a client that was injected (`client=`), so the source closes something it doesn't own. This is harmless in tests; document it or close only clients it created.
- `stream.py` sends `Connection: keep-alive`, a hop-by-hop header that HTTP/2 proxies drop or reject. It's harmless with uvicorn's HTTP/1.1 and can be removed.
- `normalize_ticker` assumes a `str`. LLM actions should coerce first (`str(raw)`), or a `None` ticker raises `AttributeError` there too. Note this for the chat implementer.

### Unverified assumptions (Massive)

These come from MASSIVE_API.md items marked **(verify)**. The code relies on them, but only the fake has exercised them:

- **Unknown tickers are silently absent from a multi-ticker snapshot response.** `add_ticker` maps "absent" to `UnknownTickerError`. If the real API returns 404 or an error body instead, an unknown symbol would become "No price available" rather than "Invalid ticker". The behaviour stays safe, but the message is wrong.
- **Snapshot symbols for share classes are `BRK.B`, not `BRK/B` or `BRKB`.**

Run the manual smoke test in DESIGN §6.5 with a real key, on one paid and one free plan if possible, before calling the Massive client done.

### Resolution of M1 and M2 (2026-12-04)

- **M1:** `MassiveSource._interval()` returns `RATE_LIMIT_RETRY_SECONDS` (60 s) in EOD mode until the end-of-day days are loaded, and the hourly `EOD_REFRESH_SECONDS` only after that. Tests: `test_eod_startup_failure_retries_in_60s_not_an_hour` (retry delays `[60, 60, 3600]`, priced after recovery) and `test_eod_interval_is_hourly_once_loaded`. `test_eod_rate_limit_retries_after_60s` previously expected a first delay of 3600, which was the bug itself; it now expects `[60, 60, 60]`.
- **M2:** `massive_api._items()` raises `ValueError` when the reply isn't a JSON object, or when its `tickers`/`results` field isn't a list. It skips items that aren't dicts or have a non-string symbol. `current_price`, `previous_close` and `EodDays.price` read nested fields defensively, through `_field()` and `positive()`, so junk values fall through the price chain instead of raising. `add_ticker` already maps `ValueError` to `MarketDataUnavailableError` (400 "No price available"). Tests: wrong-shape replies (a list, `null`, an object where a list belongs, a scalar) for both fetchers and for `add_ticker`, plus junk items and junk bar values.
- All 12 new or changed tests fail on the code before the fix and pass after it. The edge-case probe now reports a first retry after 60 s and `MarketDataUnavailableError`.

## 5. Code quality: what is good

- **Clean separation.** `GBMEngine` is pure (no clock, no asyncio, injectable RNG), so the maths is tested deterministically. `massive_api.py` is stateless HTTP and parsing, and `massive.py` holds the state. The cache has an injectable clock. Every seam the tests need exists, and none was added only for tests.
- **Concurrency reasoning is right.** Everything runs on one event loop, so no locks are needed. `add_ticker` re-checks the cache after its `await`, and `_apply` drops late results for removed tickers. A probe running `_refresh()` and `add_ticker()` concurrently in unknown mode made no duplicate API calls.
- **The cache semantics match PLAN.md §6 exactly.** An unchanged price keeps `timestamp`/`direction`, and a removed ticker can't be resurrected.
- **The free tier gets real thought.** No calls over weekends, no hourly call when nothing newer can exist, a grouped-daily 403 treated as "no data yet", and a probe ticker so the API is never asked for the whole market.
- **Security.** The key is sent only as a header. The fake asserts that `apiKey` never appears in the URL, and a test asserts the key never appears in logs.
- **Readable code.** The modules are short, the comments explain *why*, and the docstrings state contracts ("on raise nothing changes").

## 6. Test suite assessment

83 tests, well organised (one file per concern plus the conformance file), fast (~3 s), and deterministic. The statistical tests use seeded RNGs and sensible tolerances. The Massive tests drive `_run()` with a scripted `asyncio.sleep`, which is a good way to test back-off without real time passing.

Gaps worth filling:

1. ~~**EOD startup-failure recovery timing** (M1) and a **wrong-shape JSON** case (M2).~~ Added with the fixes.
2. **App wiring**: a `TestClient(app)` smoke test that runs the lifespan, checks that `/api/health` returns 200, and checks that `app.state.cache` holds 10 tickers. `main.py` currently has no test.
3. **The concurrency claims in DESIGN §6.4** (two concurrent `add_ticker` calls for one ticker; a poll seeding while an add is in flight) are argued in the docs but not tested.
4. `test_401_logged_once` calls `_log_failure` by hand instead of going through `_run`, so it tests the logger rather than the loop's use of it.
5. Two simulator-source tests rely on real sleeps (`tick_seconds=0.001`, `sleep(0.05)`). They passed 9 runs out of 9, but Windows timer granularity (~15 ms) leaves only a few ticks of margin. If they ever flake, wait on a condition instead of sleeping for a fixed time.
6. Add `pytest-cov` to the dev group so coverage can be measured.

## 7. Documentation findings

- **D1.** `CLAUDE.md` says the market data component "is summarized in the file `planning/MARKET_DATA_SUMMARY.md` with more details in the `planning/archive` folder". **Neither exists.** Create the summary, for example from DESIGN §1 and §10, and move the superseded design docs into `planning/archive/`. Alternatively, fix CLAUDE.md.
- **D2.** `MARKET_INTERFACE.md` has been superseded by `MARKET_DATA_DESIGN.md` in several places: `MarketDataUnavailableError`, polls seeding unpriced tickers, the `_wanted` set, the stream function signature. It doesn't say so. Add a banner pointing to the DESIGN doc, or archive it (see D1).
- **D3.** `MARKET_DATA_DESIGN.md` says its code "was run against the test suite in Section 9 (35 tests)". The implementation now has 83 tests; update the number or drop it.
- **D4.** `backend/` is still untracked in git (`?? backend/`). Commit it before the next agent builds on top of it.

## 8. Before the next build step

When the portfolio and watchlist APIs are built (PLAN.md §13, step 3), keep these in mind:

- Replace `DEFAULT_WATCHLIST` in `main.py` with `init_db()` + `load_priced_tickers()`, and add the snapshot task between `market.start()` and `yield`.
- Map `InvalidTickerError`, `UnknownTickerError` and `MarketDataUnavailableError` to 400 using `str(e)` (DESIGN §3.4). Once M2 is fixed, nothing else can escape.
- Call `release_if_unused()` after a watchlist delete and after a sell that deletes the position.
- Add `--timeout-graceful-shutdown 5` to the Dockerfile `CMD` and run a single uvicorn worker (DESIGN §8.5).
