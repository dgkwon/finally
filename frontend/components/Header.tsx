import { fmtSignedUsd, fmtUsd, signClass } from "@/lib/format";
import type { ConnectionStatus } from "@/lib/types";

interface Props {
  totalValue: number | null;
  cash: number | null;
  unrealizedPnl: number | null;
  status: ConnectionStatus;
}

const STATUS_LABEL: Record<ConnectionStatus, string> = {
  connected: "Live",
  reconnecting: "Reconnecting",
  disconnected: "Offline",
};

const STATUS_DOT: Record<ConnectionStatus, string> = {
  connected: "bg-up shadow-[0_0_6px_rgba(47,191,143,0.8)]",
  reconnecting: "bg-accent animate-pulse",
  disconnected: "bg-down",
};

export function Header({ totalValue, cash, unrealizedPnl, status }: Props) {
  return (
    <header className="flex flex-wrap items-center gap-x-8 gap-y-2 border-b border-line bg-panel px-4 py-2">
      <div className="flex items-baseline gap-2">
        <span className="text-lg font-bold tracking-tight text-fg">
          Fin<span className="text-accent">A</span>lly
        </span>
        <span className="hidden text-xs text-muted sm:inline">Simulated trading desk</span>
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-xs text-muted">Portfolio</span>
        <span
          data-testid="total-value"
          data-value={totalValue ?? ""}
          className="tabular text-2xl font-semibold leading-none text-accent"
        >
          {fmtUsd(totalValue)}
        </span>
        {unrealizedPnl != null && (
          <span className={`tabular text-sm ${signClass(unrealizedPnl)}`} title="Unrealized P&L">
            {fmtSignedUsd(unrealizedPnl)}
          </span>
        )}
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-xs text-muted">Cash</span>
        <span data-testid="cash-balance" data-value={cash ?? ""} className="tabular text-base text-fg">
          {fmtUsd(cash)}
        </span>
      </div>

      <div className="ml-auto flex items-center gap-2 text-xs text-muted" title={`Price stream: ${STATUS_LABEL[status]}`}>
        <span
          data-testid="connection-status"
          data-status={status}
          role="status"
          aria-label={`Price stream ${STATUS_LABEL[status]}`}
          className={`inline-block h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`}
        />
        <span>{STATUS_LABEL[status]}</span>
      </div>
    </header>
  );
}
