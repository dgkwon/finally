"use client";
import { useEffect, useRef } from "react";
import { AreaSeries, createChart, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { isoToSeconds, toChartPoints } from "@/lib/chart";
import type { Snapshot } from "@/lib/types";
import { chartOptions } from "./chartTheme";

export default function PnlChart({ history }: { history: Snapshot[] }) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Area"> | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const c = createChart(container.current, chartOptions);
    series.current = c.addSeries(AreaSeries, {
      lineColor: "#ecad0a",
      topColor: "rgba(236, 173, 10, 0.28)",
      bottomColor: "rgba(236, 173, 10, 0.02)",
      lineWidth: 2,
    });
    chart.current = c;
    return () => {
      c.remove();
      chart.current = null;
      series.current = null;
    };
  }, []);

  useEffect(() => {
    if (!series.current) return;
    const pts = toChartPoints(history.map((s) => ({ time: isoToSeconds(s.recorded_at), value: s.total_value })));
    series.current.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    chart.current?.timeScale().fitContent();
  }, [history]);

  return (
    <section className="flex min-h-0 flex-col" data-testid="pnl-chart" data-points={history.length}>
      <header className="flex items-center justify-between border-b border-edge px-3 py-2">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Portfolio Value</h2>
        <span className="font-mono text-[11px] text-muted">{history.length} pts</span>
      </header>
      <div ref={container} className="relative min-h-[140px] flex-1" />
    </section>
  );
}
