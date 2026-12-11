"use client";
import { FormEvent, useState } from "react";
import { fmtPct, fmtPrice, signClass } from "@/lib/format";
import { useFlash } from "@/lib/useFlash";
import type { PriceTick, WatchlistItem } from "@/lib/types";
import Sparkline from "./Sparkline";

interface RowProps {
  item: WatchlistItem;
  tick?: PriceTick;
  history: number[];
  selected: boolean;
  onSelect: (t: string) => void;
  onRemove: (t: string) => void;
}

export function WatchlistRow({ item, tick, history, selected, onSelect, onRemove }: RowProps) {
  const price = tick?.price ?? item.price;
  const change = tick?.change_pct ?? item.change_pct;
  const flash = useFlash(price);
  return (
    <tr
      data-testid={`watch-row-${item.ticker}`}
      onClick={() => onSelect(item.ticker)}
      className={`group cursor-pointer border-b border-edge/60 hover:bg-panel-2 ${
        selected ? "bg-panel-2 shadow-[inset_2px_0_0_var(--color-accent)]" : ""
      }`}
    >
      <td className="py-1.5 pl-3 font-mono text-[13px] font-semibold text-text">{item.ticker}</td>
      <td className="py-1.5 pr-2 text-right">
        <span
          data-testid={`price-${item.ticker}`}
          data-flash={flash || undefined}
          className={`flash-cell rounded px-1 font-mono text-[13px] tabular-nums ${flash ? `flash-${flash}` : ""}`}
        >
          {fmtPrice(price)}
        </span>
      </td>
      <td className={`py-1.5 pr-2 text-right font-mono text-xs tabular-nums ${signClass(change)}`}>
        {fmtPct(change)}
      </td>
      <td className="py-1.5 pr-1">
        <Sparkline values={history} />
      </td>
      <td className="w-6 pr-2 text-right">
        <button
          type="button"
          aria-label={`Remove ${item.ticker}`}
          data-testid={`remove-${item.ticker}`}
          onClick={(e) => {
            e.stopPropagation();
            onRemove(item.ticker);
          }}
          className="text-muted opacity-0 transition-opacity hover:text-down group-hover:opacity-100 focus:opacity-100"
        >
          ×
        </button>
      </td>
    </tr>
  );
}

interface Props {
  items: WatchlistItem[];
  prices: Record<string, PriceTick>;
  histories: Record<string, number[]>;
  selected: string | null;
  onSelect: (t: string) => void;
  onAdd: (t: string) => Promise<void>;
  onRemove: (t: string) => Promise<void>;
}

export default function Watchlist({ items, prices, histories, selected, onSelect, onAdd, onRemove }: Props) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const t = input.trim();
    if (!t) return;
    setBusy(true);
    setError(null);
    try {
      await onAdd(t);
      setInput("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (t: string) => {
    setError(null);
    try {
      await onRemove(t);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <section className="flex min-h-0 flex-col" data-testid="watchlist">
      <header className="flex items-center justify-between border-b border-edge px-3 py-2">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Watchlist</h2>
        <span className="font-mono text-[11px] text-muted">{items.length}</span>
      </header>
      <form onSubmit={submit} className="flex gap-1.5 border-b border-edge px-3 py-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Add ticker…"
          aria-label="Add ticker"
          data-testid="watch-add-input"
          className="min-w-0 flex-1 rounded border border-edge bg-bg px-2 py-1 font-mono text-xs uppercase placeholder:normal-case placeholder:text-muted focus:border-primary focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy}
          data-testid="watch-add-button"
          className="rounded bg-secondary px-2.5 py-1 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-50"
        >
          Add
        </button>
      </form>
      {error && (
        <p role="alert" data-testid="watch-error" className="px-3 py-1 text-xs text-down">
          {error}
        </p>
      )}
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        <table className="w-full border-collapse">
          <tbody>
            {items.map((item) => (
              <WatchlistRow
                key={item.ticker}
                item={item}
                tick={prices[item.ticker]}
                history={histories[item.ticker] ?? []}
                selected={selected === item.ticker}
                onSelect={onSelect}
                onRemove={remove}
              />
            ))}
          </tbody>
        </table>
        {items.length === 0 && <p className="px-3 py-4 text-xs text-muted">No tickers. Add one above.</p>}
      </div>
    </section>
  );
}
