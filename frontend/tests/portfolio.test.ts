import { describe, expect, it } from "vitest";
import { pnlClass, recalcPortfolio } from "@/lib/portfolio";
import type { Portfolio, PriceUpdate } from "@/lib/types";

const portfolio: Portfolio = {
  cash_balance: 8095,
  positions_value: 1912.4,
  total_value: 10007.4,
  unrealized_pnl: 7.4,
  positions: [
    {
      ticker: "AAPL",
      quantity: 10,
      avg_cost: 190.5,
      current_price: 191.24,
      market_value: 1912.4,
      unrealized_pnl: 7.4,
      unrealized_pnl_pct: 0.388,
    },
    {
      ticker: "TSLA",
      quantity: 2,
      avg_cost: 250,
      current_price: 250,
      market_value: 500,
      unrealized_pnl: 0,
      unrealized_pnl_pct: 0,
    },
  ],
};

const tick = (ticker: string, price: number): PriceUpdate => ({
  ticker,
  price,
  previous_price: price,
  session_open: price,
  change_pct: 0,
  direction: "flat",
  timestamp: 1,
});

describe("recalcPortfolio", () => {
  it("revalues positions from live prices and recomputes totals", () => {
    const out = recalcPortfolio(portfolio, { AAPL: tick("AAPL", 200), TSLA: tick("TSLA", 240) });
    const aapl = out.positions[0];
    expect(aapl.current_price).toBe(200);
    expect(aapl.market_value).toBeCloseTo(2000);
    expect(aapl.unrealized_pnl).toBeCloseTo(95);
    expect(aapl.unrealized_pnl_pct).toBeCloseTo(4.9869, 3);
    expect(out.positions[1].unrealized_pnl).toBeCloseTo(-20);
    expect(out.positions_value).toBeCloseTo(2480);
    expect(out.total_value).toBeCloseTo(8095 + 2480);
    expect(out.unrealized_pnl).toBeCloseTo(75);
    expect(out.cash_balance).toBe(8095);
  });

  it("falls back to the server price when no live price exists", () => {
    const out = recalcPortfolio(portfolio, {});
    expect(out.positions[0].current_price).toBe(191.24);
    expect(out.total_value).toBeCloseTo(8095 + 1912.4 + 500);
  });

  it("handles an empty portfolio", () => {
    const out = recalcPortfolio({ ...portfolio, positions: [] }, {});
    expect(out.total_value).toBe(8095);
    expect(out.unrealized_pnl).toBe(0);
  });
});

describe("pnlClass", () => {
  it("classifies profit, loss and flat", () => {
    expect(pnlClass(1)).toBe("profit");
    expect(pnlClass(-1)).toBe("loss");
    expect(pnlClass(0)).toBe("flat");
    expect(pnlClass(0.001)).toBe("flat");
  });
});
