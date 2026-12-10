import { describe, expect, it } from "vitest";
import { floorAndDedupe, isoToSeconds, pushCapped } from "@/lib/chartData";

describe("floorAndDedupe", () => {
  it("floors to whole seconds and keeps the last value per second", () => {
    const out = floorAndDedupe([
      { time: 100.2, value: 1 },
      { time: 100.7, value: 2 },
      { time: 101.1, value: 3 },
    ]);
    expect(out).toEqual([
      { time: 100, value: 2 },
      { time: 101, value: 3 },
    ]);
  });

  it("sorts unordered input strictly ascending", () => {
    const out = floorAndDedupe([
      { time: 5, value: 5 },
      { time: 3, value: 3 },
      { time: 4, value: 4 },
    ]);
    expect(out.map((p) => p.time)).toEqual([3, 4, 5]);
  });

  it("handles same-second ISO snapshots (post-trade + periodic)", () => {
    const out = floorAndDedupe([
      { time: isoToSeconds("2026-11-28T14:00:00.100000Z"), value: 10000 },
      { time: isoToSeconds("2026-11-28T14:00:00.900000Z"), value: 10010 },
    ]);
    expect(out).toHaveLength(1);
    expect(out[0].value).toBe(10010);
  });

  it("drops non-finite points and handles empty input", () => {
    expect(floorAndDedupe([])).toEqual([]);
    expect(floorAndDedupe([{ time: NaN, value: 1 }])).toEqual([]);
  });
});

describe("pushCapped", () => {
  it("drops the oldest items beyond the cap", () => {
    const buf = [1, 2, 3];
    pushCapped(buf, 4, 3);
    expect(buf).toEqual([2, 3, 4]);
  });
});
