"""Terminal demo: proves the market data simulator generates live prices.

Runs the real SimulatorSource and PriceCache (the same objects the app uses), redraws a
live price board every tick, then prints a summary of what the simulator produced.

    cd backend
    uv run python market_demo.py                    # 30 s, default watchlist
    uv run python market_demo.py -s 60 --seed 42    # longer, reproducible prices
    uv run python market_demo.py -t AAPL ZZZZ BRK.B # any valid symbols
    uv run python market_demo.py --plain            # log lines instead of a live board
"""
from __future__ import annotations

import argparse
import asyncio
import math
import os
import random
import statistics
import sys
import time
from itertools import combinations

from app.market import InvalidTickerError, PriceCache, normalize_ticker
from app.market.simulator import GBMEngine, SimulatorSource, spec_for

DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]
SPARK = "▁▂▃▄▅▆▇█"
SPARK_LEN = 30

GREEN, RED, DIM, BOLD, YELLOW, RESET = "\033[32m", "\033[31m", "\033[2m", "\033[1m", "\033[33m", "\033[0m"
FLASH_UP, FLASH_DOWN = "\033[42;30m", "\033[41;30m"
CLEAR_HOME = "\033[H\033[J"


def sparkline(values: list[float]) -> str:
    vals = values[-SPARK_LEN:]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return SPARK[3] * len(vals)
    return "".join(SPARK[int((v - lo) / (hi - lo) * (len(SPARK) - 1))] for v in vals)


def render_board(cache: PriceCache, history: dict[str, list[float]], flashed: set[str],
                 elapsed: float, total: float, tick: int) -> str:
    lines = [f"{BOLD}{YELLOW}FinAlly market simulator demo{RESET}   "
             f"tick {tick:>4}   {elapsed:5.1f}s / {total:.0f}s   {DIM}(Ctrl+C to stop){RESET}", ""]
    lines.append(f"{BOLD}{'TICKER':<7}{'PRICE':>10}  {'PREV':>10}  {'OPEN':>10}  "
                 f"{'CHG %':>8}  DIR   {'SPARKLINE':<{SPARK_LEN}}{RESET}")
    for sym in sorted(cache.tickers()):
        e = cache.get(sym)
        price = f"{e.price:>10.2f}"
        if sym in flashed:  # flash only on an actual change, like the frontend will
            price = f"{FLASH_UP if e.direction == 'up' else FLASH_DOWN}{price}{RESET}"
        color = GREEN if e.change_pct > 0 else RED if e.change_pct < 0 else ""
        arrow = {"up": f"{GREEN}▲{RESET}", "down": f"{RED}▼{RESET}", "flat": "•"}[e.direction]
        lines.append(f"{sym:<7}{price}  {e.previous_price:>10.2f}  {e.session_open:>10.2f}  "
                     f"{color}{e.change_pct:>+8.3f}{RESET}   {arrow}   {DIM}{sparkline(history[sym])}{RESET}")
    lines.append("")
    lines.append(f"{DIM}Changed this tick: {len(flashed)}/{len(cache.tickers())} tickers{RESET}")
    return "\n".join(lines)


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3 or statistics.pstdev(xs) == 0 or statistics.pstdev(ys) == 0:
        return None
    return statistics.correlation(xs, ys)


def summarise(tickers: list[str], history: dict[str, list[float]], updates: dict[str, int],
              changed_per_tick: list[int], cache: PriceCache, elapsed: float) -> None:
    ticks = len(changed_per_tick)
    print(f"\n\n{BOLD}Summary{RESET}  ({ticks} ticks in {elapsed:.1f}s, "
          f"{ticks / elapsed if elapsed else 0:.2f} ticks/s; target 2.0)\n")
    print(f"{BOLD}{'TICKER':<7}{'SECTOR':<10}{'OPEN':>10}{'LAST':>10}{'CHG %':>9}"
          f"{'LOW':>10}{'HIGH':>10}{'UPDATES':>9}{RESET}")
    for sym in tickers:
        e, h = cache.get(sym), history[sym]
        print(f"{sym:<7}{spec_for(sym).sector:<10}{e.session_open:>10.2f}{e.price:>10.2f}"
              f"{e.change_pct:>+9.3f}{min(h):>10.2f}{max(h):>10.2f}{updates[sym]:>9}")

    checks: list[tuple[str, bool]] = []
    all_positive = all(cache.get_price(t) > 0 for t in tickers)
    checks.append((f"every ticker has a positive price", all_positive))
    moved = sum(1 for t in tickers if updates[t] > 0)
    checks.append((f"{moved}/{len(tickers)} tickers moved at least once", moved == len(tickers)))
    if ticks:
        frac = statistics.mean(changed_per_tick) / len(tickers)
        checks.append((f"avg share of tickers changing per tick: {frac:.0%} (designed ~33%)",
                       0.1 < frac < 0.6))

    # Correlation of per-tick log returns: same-sector pairs should beat cross-sector pairs.
    rets = {t: [math.log(b / a) for a, b in zip(history[t], history[t][1:])] for t in tickers}
    same, cross = [], []
    for a, b in combinations(tickers, 2):
        r = pearson(rets[a], rets[b])
        if r is not None:
            (same if spec_for(a).sector == spec_for(b).sector else cross).append(r)
    if same and cross:
        s, c = statistics.mean(same), statistics.mean(cross)
        checks.append((f"avg return correlation: same sector {s:+.2f} vs cross sector {c:+.2f}",
                       s > c))
    else:
        print(f"\n{DIM}(not enough sector pairs or samples to measure correlation){RESET}")

    print(f"\n{BOLD}Checks{RESET}")
    for text, ok in checks:
        print(f"  {GREEN + 'PASS' if ok else RED + 'FAIL'}{RESET}  {text}")
    verdict = all(ok for _, ok in checks)
    print(f"\n{BOLD}{GREEN + 'Simulator is generating market data.' if verdict else RED + 'Some checks failed (try a longer run with -s).'}{RESET}")


async def run(args: argparse.Namespace) -> None:
    tickers = args.tickers
    cache = PriceCache()
    engine = GBMEngine(random.Random(args.seed)) if args.seed is not None else GBMEngine()
    source = SimulatorSource(cache, engine)
    await source.start(tickers)

    history = {t: [cache.get_price(t)] for t in tickers}
    updates = {t: 0 for t in tickers}
    last_ts = {t: cache.get(t).timestamp for t in tickers}
    changed_per_tick: list[int] = []
    start = time.monotonic()

    if args.plain:
        print("Seeded:", ", ".join(f"{t} {cache.get_price(t):.2f}" for t in tickers))
    try:
        while (elapsed := time.monotonic() - start) < args.seconds:
            await asyncio.sleep(0.5)  # same cadence as the SSE stream
            flashed = set()
            for t in tickers:
                e = cache.get(t)
                history[t].append(e.price)
                if e.timestamp != last_ts[t]:  # timestamp advances only on a real update
                    last_ts[t] = e.timestamp
                    updates[t] += 1
                    flashed.add(t)
            changed_per_tick.append(len(flashed))
            elapsed = time.monotonic() - start
            if args.plain:
                moves = "  ".join(f"{t} {cache.get_price(t):.2f}"
                                  f"{'▲' if cache.get(t).direction == 'up' else '▼'}" for t in sorted(flashed))
                print(f"[{elapsed:5.1f}s] {moves or '(no changes)'}")
            else:
                sys.stdout.write(CLEAR_HOME + render_board(cache, history, flashed, elapsed,
                                                           args.seconds, len(changed_per_tick)))
                sys.stdout.flush()
    except asyncio.CancelledError:
        pass
    finally:
        await source.stop()
    summarise(tickers, history, updates, changed_per_tick, cache, time.monotonic() - start)


def main() -> None:
    p = argparse.ArgumentParser(description="Live terminal demo of the FinAlly market simulator.")
    p.add_argument("-s", "--seconds", type=float, default=30, help="how long to run (default 30)")
    p.add_argument("-t", "--tickers", nargs="+", default=DEFAULT_TICKERS, help="symbols to simulate")
    p.add_argument("--seed", type=int, help="seed the random generator for reproducible prices")
    p.add_argument("--plain", action="store_true", help="print log lines instead of a live board")
    args = p.parse_args()
    try:  # same validation as the API; duplicates dropped, order kept
        args.tickers = list(dict.fromkeys(normalize_ticker(t) for t in args.tickers))
    except InvalidTickerError as exc:
        p.error(str(exc))
    if os.name == "nt":
        os.system("")  # turn on ANSI escape handling in the Windows console
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
