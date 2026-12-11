import { describe, expect, it } from "vitest";
import { pushCapped, toChartPoints } from "@/lib/chart";
import { fmtPct, fmtQty, fmtSigned } from "@/lib/format";
import { livePortfolio } from "@/lib/portfolio";
import type { Portfolio, PriceTick } from "@/lib/types";
import { applyTick, type Buffers } from "@/lib/usePriceStream";
import { heatColor } from "@/components/Heatmap";

const tick = (ticker: string, price: number, timestamp: number): PriceTick => ({
  ticker, price, previous_price: price, session_open: 100, change_pct: price - 100, direction: "flat", timestamp,
});

describe("toChartPoints", () => {
  it("floors to seconds, sorts and keeps the last value per second", () => {
    expect(
      toChartPoints([
        { time: 12.9, value: 3 },
        { time: 10.2, value: 1 },
        { time: 10.7, value: 2 },
      ]),
    ).toEqual([
      { time: 10, value: 2 },
      { time: 12, value: 3 },
    ]);
  });
});

describe("pushCapped", () => {
  it("drops the oldest items beyond the cap", () => {
    const b = [1, 2, 3];
    pushCapped(b, 4, 3);
    expect(b).toEqual([2, 3, 4]);
  });
});

describe("applyTick", () => {
  it("appends only when the timestamp advances, caps, and drops unpriced tickers", () => {
    const buf: Buffers = new Map();
    applyTick(buf, { AAPL: tick("AAPL", 101, 1), MSFT: tick("MSFT", 50, 1) }, 3);
    applyTick(buf, { AAPL: tick("AAPL", 101, 1) }, 3); // same timestamp: no new point; MSFT gone
    expect(buf.get("AAPL")).toHaveLength(1);
    expect(buf.has("MSFT")).toBe(false);
    for (let i = 2; i <= 6; i++) applyTick(buf, { AAPL: tick("AAPL", 100 + i, i) }, 3);
    expect(buf.get("AAPL")!.map((p) => p.value)).toEqual([104, 105, 106]);
  });
});

describe("livePortfolio", () => {
  const p: Portfolio = {
    cash_balance: 8100,
    positions_value: 1900,
    total_value: 10000,
    unrealized_pnl: 0,
    positions: [
      { ticker: "AAPL", quantity: 10, avg_cost: 190, current_price: 190, market_value: 1900, unrealized_pnl: 0, unrealized_pnl_pct: 0 },
      { ticker: "ZZZ", quantity: 1, avg_cost: 50, current_price: 55, market_value: 55, unrealized_pnl: 5, unrealized_pnl_pct: 10 },
    ],
  };
  it("revalues positions with SSE prices and keeps REST prices for the rest", () => {
    const live = livePortfolio(p, { AAPL: tick("AAPL", 200, 1) });
    expect(live.positions[0].market_value).toBe(2000);
    expect(live.positions[0].unrealized_pnl_pct).toBeCloseTo(5.263, 2);
    expect(live.positions[1].market_value).toBe(55);
    expect(live.total_value).toBe(8100 + 2055);
    expect(live.unrealized_pnl).toBe(105);
  });
});

describe("format", () => {
  it("formats quantities, percentages and signed money", () => {
    expect(fmtQty(2)).toBe("2");
    expect(fmtQty(0.12345)).toBe("0.1235");
    expect(fmtPct(0.327)).toBe("+0.33%");
    expect(fmtPct(null)).toBe("—");
    expect(fmtSigned(-7.4)).toBe("−$7.40");
  });
});

describe("heatColor", () => {
  it("is green for profit, red for loss, stronger with larger moves", () => {
    expect(heatColor(1)).toMatch(/^rgba\(34, 197, 94/);
    expect(heatColor(-1)).toMatch(/^rgba\(239, 68, 68/);
    const alpha = (c: string) => Number(c.split(",")[3].replace(")", ""));
    expect(alpha(heatColor(4))).toBeGreaterThan(alpha(heatColor(1)));
    expect(alpha(heatColor(50))).toBe(alpha(heatColor(5)));
  });
});
