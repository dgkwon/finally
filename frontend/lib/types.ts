// Types mirroring the PLAN.md Section 8 contract.

export type Direction = "up" | "down" | "flat";

export interface PriceUpdate {
  ticker: string;
  price: number;
  previous_price: number;
  session_open: number;
  change_pct: number;
  direction: Direction;
  timestamp: number; // unix epoch seconds (float)
}

export type PriceMap = Record<string, PriceUpdate>;

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
}

export interface Portfolio {
  cash_balance: number;
  positions_value: number;
  total_value: number;
  unrealized_pnl: number;
  positions: Position[];
}

export interface Trade {
  id: string;
  ticker: string;
  side: "buy" | "sell";
  quantity: number;
  price: number;
  executed_at: string;
}

export interface TradeResponse {
  trade: Trade;
  portfolio: Portfolio;
}

export interface Snapshot {
  total_value: number;
  recorded_at: string;
}

export interface WatchlistEntry {
  ticker: string;
  price: number | null;
  session_open: number | null;
  change_pct: number | null;
  added_at: string;
}

export type ActionStatus = "executed" | "failed";

export interface TradeAction {
  type: "trade";
  ticker: string;
  side: "buy" | "sell";
  quantity: number;
  status: ActionStatus;
  price?: number;
  error?: string;
}

export interface WatchlistAction {
  type: "watchlist";
  ticker: string;
  action: "add" | "remove";
  status: ActionStatus;
  error?: string;
}

export type ChatAction = TradeAction | WatchlistAction;

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  actions: ChatAction[] | null;
  created_at: string;
}

export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";
