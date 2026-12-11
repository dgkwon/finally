import { fmtMoney, fmtSigned, signClass } from "@/lib/format";
import type { ConnectionStatus } from "@/lib/types";

const DOT: Record<ConnectionStatus, string> = {
  connected: "bg-up shadow-[0_0_6px_var(--color-up)]",
  reconnecting: "bg-accent",
  disconnected: "bg-down",
};

interface Props {
  totalValue: number | null;
  cash: number | null;
  pnl: number | null;
  status: ConnectionStatus;
}

export default function Header({ totalValue, cash, pnl, status }: Props) {
  return (
    <header className="flex h-12 shrink-0 items-center gap-6 border-b border-edge bg-panel px-4">
      <div className="flex items-baseline gap-2">
        <span className="text-lg font-bold tracking-tight text-text">
          Fin<span className="text-accent">Ally</span>
        </span>
        <span className="hidden text-[10px] uppercase tracking-[0.2em] text-muted sm:inline">AI Trading Workstation</span>
      </div>
      <div className="ml-auto flex items-center gap-6 font-mono text-sm tabular-nums">
        <Stat label="Portfolio" testId="total-value" value={totalValue == null ? "—" : fmtMoney(totalValue)} strong />
        <Stat label="Cash" testId="cash-balance" value={cash == null ? "—" : fmtMoney(cash)} />
        <Stat
          label="Unrealized"
          testId="header-pnl"
          value={pnl == null ? "—" : fmtSigned(pnl)}
          className={signClass(pnl)}
        />
        <div className="flex items-center gap-2" title={`Stream ${status}`}>
          <span
            data-testid="connection-dot"
            data-status={status}
            aria-label={`Connection ${status}`}
            className={`inline-block h-2.5 w-2.5 rounded-full ${DOT[status]}`}
          />
          <span className="hidden text-[11px] uppercase tracking-wider text-muted md:inline">{status}</span>
        </div>
      </div>
    </header>
  );
}

function Stat(props: { label: string; value: string; testId: string; strong?: boolean; className?: string }) {
  return (
    <div className="flex flex-col items-end leading-tight">
      <span className="font-sans text-[10px] uppercase tracking-[0.14em] text-muted">{props.label}</span>
      <span
        data-testid={props.testId}
        className={`${props.strong ? "text-base font-semibold text-text" : "text-text"} ${props.className ?? ""}`}
      >
        {props.value}
      </span>
    </div>
  );
}
