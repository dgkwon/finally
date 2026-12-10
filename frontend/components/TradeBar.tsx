"use client";

import { useState } from "react";
import { fmtQty, fmtUsd } from "@/lib/format";
import type { Trade } from "@/lib/types";

interface Props {
  ticker: string;
  onTickerChange: (t: string) => void;
  onTrade: (ticker: string, quantity: number, side: "buy" | "sell") => Promise<Trade>;
  livePrice?: number;
}

export function TradeBar({ ticker, onTickerChange, onTrade, livePrice }: Props) {
  const [qty, setQty] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (side: "buy" | "sell") => {
    if (busy) return;
    const t = ticker.trim();
    if (!t) {
      setError("Enter a symbol to trade");
      setConfirmation(null);
      return;
    }
    const q = Number(qty);
    if (qty.trim() === "" || !Number.isFinite(q)) {
      setError("Enter a quantity");
      setConfirmation(null);
      return;
    }
    setBusy(true);
    try {
      const trade = await onTrade(t, q, side);
      setError(null);
      setConfirmation(
        `${trade.side === "buy" ? "Bought" : "Sold"} ${fmtQty(trade.quantity)} ${trade.ticker} at ${fmtUsd(trade.price)}`,
      );
      setQty("");
    } catch (err) {
      setConfirmation(null);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const estimate = livePrice && Number(qty) > 0 ? Number(qty) * livePrice : null;

  return (
    <section className="panel flex flex-wrap items-center gap-2 px-2 py-2" aria-label="Trade">
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit("buy");
        }}
      >
        <label className="flex items-center gap-1.5 text-xs text-muted">
          Symbol
          <input
            data-testid="trade-ticker"
            value={ticker}
            onChange={(e) => onTickerChange(e.target.value)}
            className="field w-24 uppercase"
            maxLength={8}
            aria-label="Trade symbol"
          />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-muted">
          Shares
          <input
            data-testid="trade-quantity"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            inputMode="decimal"
            placeholder="0"
            className="field tabular w-24 text-right"
            aria-label="Quantity"
          />
        </label>
        <button
          data-testid="trade-buy"
          type="button"
          disabled={busy}
          onClick={() => void submit("buy")}
          className="btn btn-purple min-w-16"
        >
          Buy
        </button>
        <button
          data-testid="trade-sell"
          type="button"
          disabled={busy}
          onClick={() => void submit("sell")}
          className="btn btn-sell min-w-16"
        >
          Sell
        </button>
      </form>
      <div className="min-w-0 flex-1 text-xs" aria-live="polite">
        {error ? (
          <span data-testid="trade-error" role="alert" className="text-down">
            {error}
          </span>
        ) : confirmation ? (
          <span data-testid="trade-confirmation" className="text-up">
            {confirmation}
          </span>
        ) : estimate != null ? (
          <span className="tabular text-muted">About {fmtUsd(estimate)} at market</span>
        ) : (
          <span className="text-muted">Market order, filled instantly at the last price</span>
        )}
      </div>
    </section>
  );
}
