"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import { fmtPct, fmtSignedUsd } from "@/lib/format";
import { pnlClass } from "@/lib/portfolio";
import type { Position } from "@/lib/types";

interface Props {
  positions: Position[];
  onSelect?: (ticker: string) => void;
}

interface Tile {
  position: Position;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

/** Background colour: green for profit, red for loss, intensity scaled by P&L % (saturates at 5%). */
export function tileColor(pnlPct: number): string {
  const k = Math.min(Math.abs(pnlPct) / 5, 1);
  const alpha = 0.18 + 0.62 * k;
  if (pnlPct > 0.0001) return `rgba(47,191,143,${alpha.toFixed(3)})`;
  if (pnlPct < -0.0001) return `rgba(239,84,102,${alpha.toFixed(3)})`;
  return "rgba(125,138,154,0.22)";
}

export function layoutTiles(positions: Position[], width: number, height: number): Tile[] {
  const items = positions.filter((p) => p.market_value > 0);
  if (!items.length || width <= 0 || height <= 0) return [];
  type Node = { children?: Node[]; position?: Position };
  const root = hierarchy<Node>({ children: items.map((p) => ({ position: p })) })
    .sum((d) => (d.position ? d.position.market_value : 0))
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  treemap<Node>().tile(treemapSquarify).size([width, height]).paddingInner(2).round(true)(root);
  return root.leaves().map((leaf) => {
    const l = leaf as typeof leaf & { x0: number; y0: number; x1: number; y1: number };
    return { position: leaf.data.position!, x0: l.x0, y0: l.y0, x1: l.x1, y1: l.y1 };
  });
}

export function Heatmap({ positions, onSelect }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const tiles = useMemo(() => layoutTiles(positions, size.w, size.h), [positions, size]);

  return (
    <section className="panel flex min-h-0 flex-col" aria-label="Portfolio heatmap">
      <header className="panel-head">
        <h2>Allocation</h2>
        <span className="text-muted">Size by weight, colour by P&amp;L</span>
      </header>
      <div ref={ref} data-testid="heatmap" className="relative min-h-0 flex-1 m-1.5">
        {positions.length === 0 && (
          <p className="absolute inset-0 grid place-items-center px-4 text-center text-sm text-muted">
            No positions yet. Buy a symbol from the trade bar or ask the assistant.
          </p>
        )}
        {tiles.map(({ position: p, x0, y0, x1, y1 }) => {
          const w = x1 - x0;
          const h = y1 - y0;
          const roomy = w > 64 && h > 40;
          return (
            <button
              type="button"
              key={p.ticker}
              data-testid={`heatmap-tile-${p.ticker}`}
              data-pnl={pnlClass(p.unrealized_pnl)}
              onClick={() => onSelect?.(p.ticker)}
              title={`${p.ticker} ${fmtSignedUsd(p.unrealized_pnl)} (${fmtPct(p.unrealized_pnl_pct)})`}
              className="focus-ring absolute overflow-hidden rounded-[3px] p-1.5 text-left transition-[background-color] duration-500 hover:brightness-125"
              style={{ left: x0, top: y0, width: w, height: h, backgroundColor: tileColor(p.unrealized_pnl_pct) }}
            >
              <span className="block truncate text-sm font-semibold text-fg">{p.ticker}</span>
              {roomy && (
                <span className="tabular block truncate text-xs text-fg/80">{fmtPct(p.unrealized_pnl_pct)}</span>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
}
