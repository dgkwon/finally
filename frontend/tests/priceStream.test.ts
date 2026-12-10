import { describe, expect, it } from "vitest";
import { MAIN_CHART_CAP, SPARKLINE_CAP, type TimePoint } from "@/lib/chartData";
import type { PriceMap } from "@/lib/types";
import { applyPayload } from "@/lib/usePriceStream";

const payload = (price: number, timestamp: number): PriceMap => ({
  AAPL: {
    ticker: "AAPL",
    price,
    previous_price: price,
    session_open: 190,
    change_pct: 0,
    direction: "flat",
    timestamp,
  },
});

describe("applyPayload", () => {
  it("appends a point only when the timestamp advances", () => {
    const lastTs = new Map<string, number>();
    const buffers = new Map<string, TimePoint[]>();
    let sparks: Record<string, number[]> = {};
    sparks = applyPayload(payload(190, 1), lastTs, sparks, buffers);
    const same = applyPayload(payload(190, 1), lastTs, sparks, buffers);
    expect(same).toBe(sparks); // unchanged reference → no re-render
    sparks = applyPayload(payload(191, 2), lastTs, sparks, buffers);
    expect(sparks.AAPL).toEqual([190, 191]);
    expect(buffers.get("AAPL")).toEqual([
      { time: 1, value: 190 },
      { time: 2, value: 191 },
    ]);
  });

  it("caps sparkline and chart buffers", () => {
    const lastTs = new Map<string, number>();
    const buffers = new Map<string, TimePoint[]>();
    let sparks: Record<string, number[]> = {};
    for (let i = 1; i <= MAIN_CHART_CAP + 10; i++) {
      sparks = applyPayload(payload(100 + (i % 7), i), lastTs, sparks, buffers);
    }
    expect(sparks.AAPL).toHaveLength(SPARKLINE_CAP);
    expect(buffers.get("AAPL")).toHaveLength(MAIN_CHART_CAP);
    expect(buffers.get("AAPL")![0].time).toBe(11);
  });
});
