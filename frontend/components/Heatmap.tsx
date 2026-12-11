"use client";
import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import { useEffect, useMemo, useRef, useState } from "react";
import { fmtPct } from "@/lib/format";
import type { Position } from "@/lib/types";

/** Green for profit, red for loss; intensity grows with |P&L %|, saturating at 5%. */
export function heatColor(pnlPct: number): string {
  const t = Math.min(Math.abs(pnlPct) / 5, 1);
  const alpha = (0.18 + 0.62 * t).toFixed(2);
  if (pnlPct > 0) return `rgba(34, 197, 94, ${alpha})`;
  if (pnlPct < 0) return `rgba(239, 68, 68, ${alpha})`;
  return "rgba(125, 135, 148, 0.25)";
}

interface Leaf {
  ticker: string;
  value: number;
  pnlPct: number;
}

interface Props {
  positions: Position[];
  onSelect?: (t: string) => void;
}

export default function Heatmap({ positions, onSelect }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const tiles = useMemo(() => {
    const leaves: Leaf[] = positions
      .filter((p) => p.market_value > 0)
      .map((p) => ({ ticker: p.ticker, value: p.market_value, pnlPct: p.unrealized_pnl_pct }));
    if (!leaves.length || !size.w || !size.h) return [];
    const root = hierarchy<{ children?: Leaf[] } | Leaf>({ children: leaves })
      .sum((d) => ("value" in d ? d.value : 0))
      .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
    treemap<{ children?: Leaf[] } | Leaf>().tile(treemapSquarify).size([size.w, size.h]).paddingInner(2)(root);
    return root.leaves().map((n) => {
      const r = n as unknown as { x0: number; y0: number; x1: number; y1: number; data: Leaf };
      return { ...r.data, x: r.x0, y: r.y0, w: r.x1 - r.x0, h: r.y1 - r.y0 };
    });
  }, [positions, size]);

  const total = positions.reduce((s, p) => s + p.market_value, 0);

  return (
    <section className="flex min-h-0 flex-col" data-testid="heatmap">
      <header className="flex items-center justify-between border-b border-edge px-3 py-2">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Portfolio Heatmap</h2>
        <span className="text-[11px] text-muted">size = weight · color = P&amp;L</span>
      </header>
      <div ref={box} className="relative min-h-[140px] flex-1 overflow-hidden p-0.5">
        {positions.length === 0 && (
          <p className="absolute inset-0 grid place-items-center text-xs text-muted">No positions yet</p>
        )}
        {tiles.map((t) => (
          <button
            type="button"
            key={t.ticker}
            data-testid={`heat-${t.ticker}`}
            data-pnl={t.pnlPct > 0 ? "profit" : t.pnlPct < 0 ? "loss" : "flat"}
            onClick={() => onSelect?.(t.ticker)}
            title={`${t.ticker}: ${((t.value / total) * 100).toFixed(1)}% of positions, ${fmtPct(t.pnlPct)}`}
            className="absolute flex flex-col items-center justify-center overflow-hidden rounded-sm border border-white/5 text-center transition-[background-color] duration-500"
            style={{ left: t.x, top: t.y, width: t.w, height: t.h, backgroundColor: heatColor(t.pnlPct) }}
          >
            {t.w > 38 && t.h > 22 && (
              <>
                <span className="font-mono text-xs font-semibold text-white">{t.ticker}</span>
                {t.h > 36 && <span className="font-mono text-[10px] text-white/80">{fmtPct(t.pnlPct)}</span>}
              </>
            )}
          </button>
        ))}
      </div>
    </section>
  );
}
