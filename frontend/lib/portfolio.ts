import type { Portfolio, PriceMap } from "./types";

/** Re-value positions with the latest SSE prices between REST fetches. */
export function livePortfolio(p: Portfolio, prices: PriceMap): Portfolio {
  const positions = p.positions.map((pos) => {
    const current = prices[pos.ticker]?.price ?? pos.current_price;
    const market_value = pos.quantity * current;
    const cost = pos.quantity * pos.avg_cost;
    const unrealized_pnl = market_value - cost;
    return {
      ...pos,
      current_price: current,
      market_value,
      unrealized_pnl,
      unrealized_pnl_pct: cost ? (unrealized_pnl / cost) * 100 : 0,
    };
  });
  const positions_value = positions.reduce((s, x) => s + x.market_value, 0);
  return {
    cash_balance: p.cash_balance,
    positions,
    positions_value,
    total_value: p.cash_balance + positions_value,
    unrealized_pnl: positions.reduce((s, x) => s + x.unrealized_pnl, 0),
  };
}
