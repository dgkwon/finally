"use client";

import { useState, type FormEvent } from "react";
import { fmtPct, signClass } from "@/lib/format";
import type { PriceMap, WatchlistEntry } from "@/lib/types";
import { PriceCell } from "./PriceCell";
import { Sparkline } from "./Sparkline";

interface Props {
  entries: WatchlistEntry[];
  prices: PriceMap;
  sparks: Record<string, number[]>;
  selected: string | null;
  onSelect: (ticker: string) => void;
  onAdd: (ticker: string) => Promise<void>;
  onRemove: (ticker: string) => Promise<void>;
}

export function Watchlist({ entries, prices, sparks, selected, onSelect, onAdd, onRemove }: Props) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const t = input.trim();
    if (!t || busy) return;
    setBusy(true);
    try {
      await onAdd(t);
      setInput("");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (ticker: string) => {
    try {
      await onRemove(ticker);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <section data-testid="watchlist" className="panel flex min-h-0 flex-col" aria-label="Watchlist">
      <header className="panel-head">
        <h2>Watchlist</h2>
        <span className="text-muted">{entries.length} symbols</span>
      </header>
      <form onSubmit={submit} className="flex gap-1 border-b border-line px-2 py-2">
        <input
          data-testid="watchlist-add-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Add symbol, e.g. PYPL"
          aria-label="Ticker to add"
          className="field min-w-0 flex-1 uppercase placeholder:normal-case"
          maxLength={8}
        />
        <button data-testid="watchlist-add-button" type="submit" disabled={busy} className="btn btn-blue">
          Add
        </button>
      </form>
      {error && (
        <p data-testid="watchlist-error" role="alert" className="border-b border-line px-2 py-1 text-xs text-down">
          {error}
        </p>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel text-xs text-muted">
            <tr>
              <th className="px-2 py-1 text-left font-normal">Symbol</th>
              <th className="px-1 py-1 text-right font-normal">Last</th>
              <th className="px-1 py-1 text-right font-normal">Chg</th>
              <th className="px-1 py-1 font-normal">
                <span className="sr-only">Trend</span>
              </th>
              <th className="w-6" />
            </tr>
          </thead>
          <tbody>
            {entries.length === 0 && (
              <tr>
                <td colSpan={5} className="px-2 py-6 text-center text-muted">
                  Add a symbol above to start watching it.
                </td>
              </tr>
            )}
            {entries.map((e) => {
              const live = prices[e.ticker];
              const price = live?.price ?? e.price;
              const change = live?.change_pct ?? e.change_pct;
              const isSel = selected === e.ticker;
              return (
                <tr
                  key={e.ticker}
                  data-testid={`watchlist-row-${e.ticker}`}
                  aria-selected={isSel}
                  onClick={() => onSelect(e.ticker)}
                  className={`group cursor-pointer border-b border-line/60 hover:bg-raised ${
                    isSel ? "row-selected bg-raised" : ""
                  }`}
                >
                  <td className="px-2 py-1.5 font-semibold tracking-wide text-fg">
                    <button
                      type="button"
                      className="focus-ring text-left"
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onSelect(e.ticker);
                      }}
                    >
                      {e.ticker}
                    </button>
                  </td>
                  <td className="px-1 py-1.5 text-right">
                    <PriceCell ticker={e.ticker} price={price} />
                  </td>
                  <td
                    data-testid={`change-${e.ticker}`}
                    data-value={change ?? ""}
                    className={`tabular px-1 py-1.5 text-right ${signClass(change)}`}
                  >
                    {fmtPct(change)}
                  </td>
                  <td className="px-1 py-1">
                    <Sparkline values={sparks[e.ticker] ?? []} baseline={live?.session_open ?? e.session_open} />
                  </td>
                  <td className="pr-1 text-right">
                    <button
                      type="button"
                      data-testid={`watchlist-remove-${e.ticker}`}
                      aria-label={`Remove ${e.ticker} from watchlist`}
                      title={`Remove ${e.ticker}`}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        void remove(e.ticker);
                      }}
                      className="focus-ring rounded px-1 text-muted opacity-40 hover:text-down hover:opacity-100 group-hover:opacity-100"
                    >
                      ×
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
