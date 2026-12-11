import type { Portfolio, Position, PriceMap } from "./types";

/**
 * Recalculate position values and totals from live SSE prices, between REST fetches.
 * Positions without a live price keep the server's current_price.
 */
export function recalcPortfolio(portfolio: Portfolio, prices: PriceMap): Portfolio {
  let positionsValue = 0;
  let pnl = 0;
  const positions: Position[] = portfolio.positions.map((p) => {
    const live = prices[p.ticker]?.price;
    const current = typeof live === "number" && Number.isFinite(live) ? live : p.current_price;
    const marketValue = p.quantity * current;
    const cost = p.quantity * p.avg_cost;
    const unrealized = marketValue - cost;
    const pct = p.avg_cost > 0 ? ((current - p.avg_cost) / p.avg_cost) * 100 : 0;
    positionsValue += marketValue;
    pnl += unrealized;
    return {
      ...p,
      current_price: current,
      market_value: marketValue,
      unrealized_pnl: unrealized,
      unrealized_pnl_pct: pct,
    };
  });
  return {
    cash_balance: portfolio.cash_balance,
    positions_value: positionsValue,
    total_value: portfolio.cash_balance + positionsValue,
    unrealized_pnl: pnl,
    positions,
  };
}

export type PnlClass = "profit" | "loss" | "flat";

export function pnlClass(pnl: number): PnlClass {
  if (pnl > 0.005) return "profit";
  if (pnl < -0.005) return "loss";
  return "flat";
}
