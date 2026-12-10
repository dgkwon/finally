"use client";

import { useEffect, useMemo, useRef } from "react";
import { BaselineSeries, createChart, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { floorAndDedupe, isoToSeconds } from "@/lib/chartData";
import { fmtSignedUsd, signClass } from "@/lib/format";
import type { Snapshot } from "@/lib/types";
import { baseChartOptions } from "./charts";

const STARTING_VALUE = 10000;

interface Props {
  history: Snapshot[];
}

export function PnlChart({ history }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Baseline"> | null>(null);

  const data = useMemo(
    () => floorAndDedupe(history.map((s) => ({ time: isoToSeconds(s.recorded_at), value: s.total_value }))),
    [history],
  );

  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, {
      ...baseChartOptions,
      timeScale: { ...baseChartOptions.timeScale, secondsVisible: false },
    });
    const series = chart.addSeries(BaselineSeries, {
      baseValue: { type: "price", price: STARTING_VALUE },
      topLineColor: "#2fbf8f",
      topFillColor1: "rgba(47,191,143,0.25)",
      topFillColor2: "rgba(47,191,143,0.02)",
      bottomLineColor: "#ef5466",
      bottomFillColor1: "rgba(239,84,102,0.02)",
      bottomFillColor2: "rgba(239,84,102,0.25)",
      lineWidth: 2,
    });
    chartRef.current = chart;
    seriesRef.current = series;
    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);

  useEffect(() => {
    seriesRef.current?.setData(data.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    chartRef.current?.timeScale().fitContent();
  }, [data]);

  const last = data.length ? data[data.length - 1].value : null;
  const delta = last != null ? last - STARTING_VALUE : null;

  return (
    <section className="panel flex min-h-0 flex-col" aria-label="Portfolio value over time">
      <header className="panel-head">
        <h2>Portfolio value</h2>
        {delta != null && (
          <span className={`tabular ${signClass(delta)}`}>{fmtSignedUsd(delta)} vs $10,000 start</span>
        )}
      </header>
      <div className="relative min-h-0 flex-1">
        <div ref={containerRef} data-testid="pnl-chart" data-points={data.length} className="absolute inset-0" />
        {data.length === 0 && (
          <p className="pointer-events-none absolute inset-0 grid place-items-center text-sm text-muted">
            Snapshots appear every 30 seconds and after each trade.
          </p>
        )}
      </div>
    </section>
  );
}
