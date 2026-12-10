import { fmtPct, fmtPrice, fmtQty, fmtSignedUsd, fmtUsd, signClass } from "@/lib/format";
import type { Position } from "@/lib/types";

interface Props {
  positions: Position[];
  onSelect?: (ticker: string) => void;
}

export function PositionsTable({ positions, onSelect }: Props) {
  return (
    <section className="panel flex min-h-0 flex-col" aria-label="Positions">
      <header className="panel-head">
        <h2>Positions</h2>
        <span className="text-muted">{positions.length} open</span>
      </header>
      <div className="min-h-0 flex-1 overflow-auto">
        <table data-testid="positions-table" className="w-full text-sm">
          <thead className="sticky top-0 bg-panel text-xs text-muted">
            <tr>
              <th className="px-2 py-1 text-left font-normal">Symbol</th>
              <th className="px-2 py-1 text-right font-normal">Qty</th>
              <th className="px-2 py-1 text-right font-normal">Avg cost</th>
              <th className="px-2 py-1 text-right font-normal">Last</th>
              <th className="px-2 py-1 text-right font-normal">Value</th>
              <th className="px-2 py-1 text-right font-normal">P&amp;L</th>
              <th className="px-2 py-1 text-right font-normal">Return</th>
            </tr>
          </thead>
          <tbody>
            {positions.length === 0 && (
              <tr>
                <td colSpan={7} className="px-2 py-6 text-center text-muted">
                  You hold no shares. Your $10,000 is all cash.
                </td>
              </tr>
            )}
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-b border-line/60 hover:bg-raised"
              >
                <td className="px-2 py-1.5 font-semibold tracking-wide text-fg">{p.ticker}</td>
                <td data-testid={`position-qty-${p.ticker}`} data-value={p.quantity} className="tabular px-2 text-right">
                  {fmtQty(p.quantity)}
                </td>
                <td className="tabular px-2 text-right text-muted">{fmtPrice(p.avg_cost)}</td>
                <td className="tabular px-2 text-right">{fmtPrice(p.current_price)}</td>
                <td className="tabular px-2 text-right">{fmtUsd(p.market_value)}</td>
                <td className={`tabular px-2 text-right ${signClass(p.unrealized_pnl)}`}>
                  {fmtSignedUsd(p.unrealized_pnl)}
                </td>
                <td className={`tabular px-2 text-right ${signClass(p.unrealized_pnl_pct)}`}>
                  {fmtPct(p.unrealized_pnl_pct)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
