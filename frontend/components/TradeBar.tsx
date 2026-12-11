"use client";
import { FormEvent, useEffect, useState } from "react";
import { fmtPrice, fmtQty } from "@/lib/format";
import type { Trade } from "@/lib/types";

interface Props {
  defaultTicker: string | null;
  onTrade: (ticker: string, quantity: number, side: "buy" | "sell") => Promise<Trade>;
}

export default function TradeBar({ defaultTicker, onTrade }: Props) {
  const [ticker, setTicker] = useState(defaultTicker ?? "");
  const [qty, setQty] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  // Follow the selected ticker.
  useEffect(() => {
    if (defaultTicker) setTicker(defaultTicker);
  }, [defaultTicker]);

  const submit = async (side: "buy" | "sell", e?: FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      const n = Number(qty);
      const t = await onTrade(ticker.trim(), Number.isFinite(n) ? n : 0, side);
      setResult({ ok: true, text: `${side === "buy" ? "Bought" : "Sold"} ${fmtQty(t.quantity)} ${t.ticker} @ ${fmtPrice(t.price)}` });
    } catch (err) {
      setResult({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={(e) => submit("buy", e)}
      className="flex flex-wrap items-center gap-2 border-b border-edge bg-panel px-3 py-2"
      data-testid="trade-bar"
    >
      <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Trade</span>
      <input
        value={ticker}
        onChange={(e) => setTicker(e.target.value)}
        placeholder="Ticker"
        aria-label="Trade ticker"
        data-testid="trade-ticker"
        className="w-24 rounded border border-edge bg-bg px-2 py-1 font-mono text-xs uppercase placeholder:normal-case placeholder:text-muted focus:border-primary focus:outline-none"
      />
      <input
        value={qty}
        onChange={(e) => setQty(e.target.value)}
        placeholder="Qty"
        aria-label="Trade quantity"
        inputMode="decimal"
        data-testid="trade-qty"
        className="w-20 rounded border border-edge bg-bg px-2 py-1 font-mono text-xs placeholder:text-muted focus:border-primary focus:outline-none"
      />
      <button
        type="submit"
        disabled={busy}
        data-testid="buy-button"
        className="rounded bg-up/85 px-3 py-1 text-xs font-bold text-white hover:bg-up disabled:opacity-50"
      >
        BUY
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => submit("sell")}
        data-testid="sell-button"
        className="rounded bg-down/85 px-3 py-1 text-xs font-bold text-white hover:bg-down disabled:opacity-50"
      >
        SELL
      </button>
      {result && (
        <span
          role={result.ok ? "status" : "alert"}
          data-testid={result.ok ? "trade-success" : "trade-error"}
          className={`text-xs ${result.ok ? "text-up" : "text-down"}`}
        >
          {result.text}
        </span>
      )}
    </form>
  );
}
