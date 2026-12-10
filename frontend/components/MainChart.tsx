"use client";

import { useEffect, useRef } from "react";
import {
  AreaSeries,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { floorAndDedupe, type TimePoint } from "@/lib/chartData";
import { fmtPct, fmtPrice, signClass } from "@/lib/format";
import type { PriceUpdate } from "@/lib/types";
import { baseChartOptions } from "./charts";

interface Props {
  ticker: string | null;
  latest: PriceUpdate | undefined;
  buffers: React.RefObject<Map<string, TimePoint[]>>;
}

export function MainChart({ ticker, latest, buffers }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Area"> | null>(null);
  const lastTimeRef = useRef<number>(-Infinity);

  // Create the chart once, client-side only.
  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, baseChartOptions);
    const series = chart.addSeries(AreaSeries, {
      lineColor: "#209dd7",
      topColor: "rgba(32,157,215,0.28)",
      bottomColor: "rgba(32,157,215,0.02)",
      lineWidth: 2,
      priceLineColor: "#ecad0a",
    });
    chartRef.current = chart;
    seriesRef.current = series;
    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);

  // Re-seed from the buffer whenever the selected ticker changes.
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    const data = ticker ? floorAndDedupe(buffers.current.get(ticker) ?? []) : [];
    series.setData(data.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    lastTimeRef.current = data.length ? data[data.length - 1].time : -Infinity;
    chartRef.current?.timeScale().fitContent();
  }, [ticker, buffers]);

  // Append live ticks with series.update() — only when the timestamp advances.
  const ts = latest?.timestamp;
  const price = latest?.price;
  useEffect(() => {
    const series = seriesRef.current;
    if (!series || ts == null || price == null) return;
    const t = Math.floor(ts);
    if (t < lastTimeRef.current) return;
    series.update({ time: t as UTCTimestamp, value: price });
    lastTimeRef.current = t;
  }, [ts, price]);

  return (
    <section className="panel flex min-h-0 flex-col" aria-label="Price chart">
      <header className="panel-head">
        <h2 className="flex items-baseline gap-3">
          <span className="text-base font-semibold tracking-wide text-accent">{ticker ?? "No symbol"}</span>
          {latest && (
            <>
              <span className="tabular text-base text-fg">{fmtPrice(latest.price)}</span>
              <span className={`tabular text-sm ${signClass(latest.change_pct)}`}>{fmtPct(latest.change_pct)}</span>
            </>
          )}
        </h2>
        <span className="text-muted">
          {latest ? `Session open ${fmtPrice(latest.session_open)}` : "Waiting for prices"}
        </span>
      </header>
      <div
        ref={containerRef}
        data-testid="main-chart"
        data-ticker={ticker ?? ""}
        className="relative min-h-0 flex-1"
      />
    </section>
  );
}
