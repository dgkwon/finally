import { fmtMoney, fmtPct, fmtPrice, fmtQty, fmtSigned, signClass } from "@/lib/format";
import type { Position } from "@/lib/types";

interface Props {
  positions: Position[];
  onSelect?: (t: string) => void;
}

export default function PositionsTable({ positions, onSelect }: Props) {
  return (
    <section className="flex min-h-0 flex-col" data-testid="positions">
      <header className="border-b border-edge px-3 py-2">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Positions</h2>
      </header>
      <div className="scroll-thin min-h-0 flex-1 overflow-auto">
        <table className="w-full border-collapse font-mono text-xs tabular-nums">
          <thead className="sticky top-0 bg-panel text-[10px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-3 py-1.5 text-left font-medium">Ticker</th>
              <th className="px-2 py-1.5 text-right font-medium">Qty</th>
              <th className="px-2 py-1.5 text-right font-medium">Avg Cost</th>
              <th className="px-2 py-1.5 text-right font-medium">Price</th>
              <th className="px-2 py-1.5 text-right font-medium">Value</th>
              <th className="px-2 py-1.5 text-right font-medium">Unrl. P&amp;L</th>
              <th className="px-3 py-1.5 text-right font-medium">%</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-b border-edge/60 hover:bg-panel-2"
              >
                <td className="px-3 py-1.5 font-semibold text-text">{p.ticker}</td>
                <td className="px-2 py-1.5 text-right" data-testid={`position-qty-${p.ticker}`}>
                  {fmtQty(p.quantity)}
                </td>
                <td className="px-2 py-1.5 text-right">{fmtPrice(p.avg_cost)}</td>
                <td className="px-2 py-1.5 text-right">{fmtPrice(p.current_price)}</td>
                <td className="px-2 py-1.5 text-right">{fmtMoney(p.market_value)}</td>
                <td className={`px-2 py-1.5 text-right ${signClass(p.unrealized_pnl)}`}>{fmtSigned(p.unrealized_pnl)}</td>
                <td className={`px-3 py-1.5 text-right ${signClass(p.unrealized_pnl_pct)}`}>
                  {fmtPct(p.unrealized_pnl_pct)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {positions.length === 0 && <p className="px-3 py-4 text-xs text-muted">No open positions</p>}
      </div>
    </section>
  );
}
