"use client";

import { useEffect, useRef, useState } from "react";
import { MAIN_CHART_CAP, SPARKLINE_CAP, pushCapped, type TimePoint } from "./chartData";
import type { ConnectionStatus, PriceMap } from "./types";

const STALE_MS = 4000; // server pushes every ~500ms; silence this long means a dead stream
const RETRY_MS = 2000;

export interface PriceStream {
  prices: PriceMap;
  status: ConnectionStatus;
  /** Last SPARKLINE_CAP prices per ticker, accumulated since page load. */
  sparks: Record<string, number[]>;
  /** Main chart buffers (last MAIN_CHART_CAP points per ticker). Mutable; read on demand. */
  chartBuffers: React.RefObject<Map<string, TimePoint[]>>;
}

/**
 * Folds one SSE payload into the accumulated buffers. A point is appended only
 * when the ticker's timestamp advances (PLAN.md Section 8).
 * Returns the next sparks object (same reference if nothing changed).
 */
export function applyPayload(
  payload: PriceMap,
  lastTs: Map<string, number>,
  sparks: Record<string, number[]>,
  chartBuffers: Map<string, TimePoint[]>,
): Record<string, number[]> {
  let next = sparks;
  for (const [ticker, u] of Object.entries(payload)) {
    if (!u || typeof u.price !== "number") continue;
    const prev = lastTs.get(ticker);
    if (prev !== undefined && u.timestamp <= prev) continue;
    lastTs.set(ticker, u.timestamp);
    if (next === sparks) next = { ...sparks };
    next[ticker] = [...(sparks[ticker] ?? []), u.price].slice(-SPARKLINE_CAP);
    let buf = chartBuffers.get(ticker);
    if (!buf) {
      buf = [];
      chartBuffers.set(ticker, buf);
    }
    pushCapped(buf, { time: u.timestamp, value: u.price }, MAIN_CHART_CAP);
  }
  return next;
}

export function usePriceStream(url = "/api/stream/prices"): PriceStream {
  const [prices, setPrices] = useState<PriceMap>({});
  const [status, setStatus] = useState<ConnectionStatus>("reconnecting");
  const [sparks, setSparks] = useState<Record<string, number[]>>({});
  const chartBuffers = useRef<Map<string, TimePoint[]>>(new Map());
  const lastTs = useRef<Map<string, number>>(new Map());
  const sparksRef = useRef<Record<string, number[]>>({});

  useEffect(() => {
    if (typeof EventSource === "undefined") {
      setStatus("disconnected");
      return;
    }
    let es: EventSource | null = null;
    let lastMessage = Date.now();
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      es?.close();
      lastMessage = Date.now();
      const source = new EventSource(url);
      es = source;
      source.onopen = () => {
        if (es !== source) return;
        lastMessage = Date.now();
        setStatus("connected");
      };
      source.onmessage = (ev: MessageEvent) => {
        if (es !== source) return;
        lastMessage = Date.now();
        let payload: PriceMap;
        try {
          payload = JSON.parse(ev.data) as PriceMap;
        } catch {
          return;
        }
        setStatus("connected");
        setPrices(payload);
        const next = applyPayload(payload, lastTs.current, sparksRef.current, chartBuffers.current);
        if (next !== sparksRef.current) {
          sparksRef.current = next;
          setSparks(next);
        }
      };
      source.onerror = () => {
        if (es !== source) return;
        if (source.readyState === EventSource.CLOSED) {
          // The browser gave up (e.g. HTTP error): retry ourselves.
          setStatus("disconnected");
          scheduleRetry();
        } else {
          // Built-in EventSource retry in progress.
          setStatus("reconnecting");
        }
      };
    };

    const scheduleRetry = () => {
      if (retryTimer || disposed) return;
      retryTimer = setTimeout(() => {
        retryTimer = null;
        setStatus("reconnecting");
        connect();
      }, RETRY_MS);
    };

    // Browser offline: drop the stream now rather than waiting for the watchdog.
    let offline = false;
    const onOffline = () => {
      offline = true;
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      es?.close();
      es = null;
      setStatus("disconnected");
    };
    const onOnline = () => {
      offline = false;
      setStatus("reconnecting");
      connect();
    };
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);

    // Watchdog: a connection that has gone silent is treated as broken.
    const watchdog = setInterval(() => {
      if (!offline && Date.now() - lastMessage > STALE_MS && !retryTimer) {
        setStatus((s) => (s === "connected" ? "reconnecting" : s));
        connect();
      }
    }, 1000);

    connect();
    return () => {
      disposed = true;
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
      clearInterval(watchdog);
      if (retryTimer) clearTimeout(retryTimer);
      es?.close();
    };
  }, [url]);

  return { prices, status, sparks, chartBuffers };
}
