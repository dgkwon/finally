import type { ChatMessage, Portfolio, PriceUpdate, WatchlistEntry } from "@/lib/types";

export const watchlistFixture: WatchlistEntry[] = [
  { ticker: "AAPL", price: 190.12, session_open: 189.5, change_pct: 0.327, added_at: "2026-11-28T14:00:00Z" },
  { ticker: "MSFT", price: 410, session_open: 412, change_pct: -0.4854, added_at: "2026-11-28T14:00:01Z" },
];

export function tick(ticker: string, price: number, timestamp = 1, session_open = price): PriceUpdate {
  return {
    ticker,
    price,
    previous_price: price,
    session_open,
    change_pct: ((price - session_open) / session_open) * 100,
    direction: "flat",
    timestamp,
  };
}

export const portfolioFixture: Portfolio = {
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
  ],
};

export const chatFixture: ChatMessage[] = [
  { id: "1", role: "user", content: "Buy 5 NVDA", actions: null, created_at: "2026-11-28T14:00:00Z" },
  {
    id: "2",
    role: "assistant",
    content: "Placing a buy for 5 NVDA and selling 3 TSLA.",
    actions: [
      { type: "trade", ticker: "NVDA", side: "buy", quantity: 5, status: "executed", price: 875.2 },
      { type: "trade", ticker: "TSLA", side: "sell", quantity: 3, status: "failed", error: "Insufficient shares: hold 0" },
      { type: "watchlist", ticker: "PYPL", action: "add", status: "executed" },
    ],
    created_at: "2026-11-28T14:00:01Z",
  },
];
