import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Heatmap, layoutTiles, tileColor } from "@/components/Heatmap";
import type { Position } from "@/lib/types";

const pos = (ticker: string, market_value: number, pnl: number): Position => ({
  ticker,
  quantity: 1,
  avg_cost: market_value - pnl,
  current_price: market_value,
  market_value,
  unrealized_pnl: pnl,
  unrealized_pnl_pct: (pnl / (market_value - pnl)) * 100,
});

describe("layoutTiles", () => {
  it("sizes tiles by market value", () => {
    const tiles = layoutTiles([pos("A", 300, 1), pos("B", 100, -1)], 400, 100);
    const area = (t: (typeof tiles)[0]) => (t.x1 - t.x0) * (t.y1 - t.y0);
    const a = tiles.find((t) => t.position.ticker === "A")!;
    const b = tiles.find((t) => t.position.ticker === "B")!;
    expect(area(a)).toBeGreaterThan(area(b) * 2);
  });

  it("returns nothing for zero size", () => {
    expect(layoutTiles([pos("A", 1, 0)], 0, 0)).toEqual([]);
  });
});

describe("tileColor", () => {
  it("is green for profit, red for loss, and more intense for bigger moves", () => {
    expect(tileColor(2)).toMatch(/^rgba\(47,191,143/);
    expect(tileColor(-2)).toMatch(/^rgba\(239,84,102/);
    const alpha = (c: string) => Number(c.split(",")[3].replace(")", ""));
    expect(alpha(tileColor(4))).toBeGreaterThan(alpha(tileColor(1)));
  });
});

describe("Heatmap", () => {
  const desc = {
    w: Object.getOwnPropertyDescriptor(HTMLElement.prototype, "clientWidth"),
    h: Object.getOwnPropertyDescriptor(HTMLElement.prototype, "clientHeight"),
  };
  beforeEach(() => {
    Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => 400 });
    Object.defineProperty(HTMLElement.prototype, "clientHeight", { configurable: true, get: () => 200 });
  });
  afterEach(() => {
    if (desc.w) Object.defineProperty(HTMLElement.prototype, "clientWidth", desc.w);
    if (desc.h) Object.defineProperty(HTMLElement.prototype, "clientHeight", desc.h);
  });

  it("renders a tile per position with its P&L class", () => {
    render(<Heatmap positions={[pos("AAPL", 2000, 50), pos("TSLA", 500, -20), pos("V", 300, 0)]} />);
    expect(screen.getByTestId("heatmap-tile-AAPL")).toHaveAttribute("data-pnl", "profit");
    expect(screen.getByTestId("heatmap-tile-TSLA")).toHaveAttribute("data-pnl", "loss");
    expect(screen.getByTestId("heatmap-tile-V")).toHaveAttribute("data-pnl", "flat");
  });

  it("shows an empty state without positions", () => {
    render(<Heatmap positions={[]} />);
    expect(screen.getByTestId("heatmap")).toHaveTextContent("No positions yet");
  });
});
