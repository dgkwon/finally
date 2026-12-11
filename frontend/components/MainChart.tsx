"use client";
import { useEffect, useRef } from "react";
import { createChart, LineSeries, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { toChartPoints } from "@/lib/chart";
import { fmtPct, fmtPrice, signClass } from "@/lib/format";
import type { PriceTick } from "@/lib/types";
import type { Buffers } from "@/lib/usePriceStream";
import { chartOptions } from "./chartTheme";

interface Props {
  ticker: string | null;
  tick?: PriceTick;
  buffers: Buffers;
}

export default function MainChart({ ticker, tick, buffers }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Line"> | null>(null);

  // Create once on mount (client only); remove on unmount.
  useEffect(() => {
    if (!container.current) return;
    const c = createChart(container.current, chartOptions);
    series.current = c.addSeries(LineSeries, {
      color: "#209dd7",
      lineWidth: 2,
      priceLineColor: "#ecad0a",
      lastValueVisible: true,
    });
    chart.current = c;
    return () => {
      c.remove();
      chart.current = null;
      series.current = null;
    };
  }, []);

  // Re-seed from the buffer when the selected ticker changes.
  useEffect(() => {
    if (!series.current) return;
    const buf = ticker ? buffers.get(ticker) ?? [] : [];
    series.current.setData(
      toChartPoints(buf).map((p) => ({ time: p.time as UTCTimestamp, value: p.value })),
    );
    chart.current?.timeScale().fitContent();
  }, [ticker, buffers]);

  // Append live ticks only when the timestamp advances.
  const ts = tick?.timestamp;
  const price = tick?.price;
  useEffect(() => {
    if (!series.current || ts == null || price == null) return;
    try {
      series.current.update({ time: Math.floor(ts) as UTCTimestamp, value: price });
    } catch {
      /* out-of-order time after a re-seed: the next tick catches up */
    }
  }, [ts, price]);

  return (
    <section className="flex min-h-0 flex-1 flex-col" data-testid="main-chart">
      <header className="flex items-baseline gap-3 border-b border-edge px-3 py-2">
        <h2 className="font-mono text-sm font-semibold text-accent" data-testid="chart-ticker">
          {ticker ?? "—"}
        </h2>
        <span className="font-mono text-sm tabular-nums text-text">{fmtPrice(tick?.price)}</span>
        <span className={`font-mono text-xs tabular-nums ${signClass(tick?.change_pct)}`}>
          {fmtPct(tick?.change_pct)}
        </span>
        <span className="ml-auto text-[10px] uppercase tracking-[0.14em] text-muted">Since page load</span>
      </header>
      <div ref={container} className="relative min-h-[180px] flex-1" />
    </section>
  );
}
