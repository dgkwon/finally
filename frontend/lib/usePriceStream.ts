"use client";
// One EventSource to /api/stream/prices: latest prices, connection status and per-ticker
// price buffers (appended only when a ticker's timestamp advances, capped).
import { useEffect, useRef, useState } from "react";
import { MAIN_CHART_CAP, pushCapped } from "./chart";
import type { ConnectionStatus, PriceMap } from "./types";

export interface RawPoint {
  time: number; // float seconds
  value: number;
}

export type Buffers = Map<string, RawPoint[]>;

const RECONNECT_MS = 3000;
/** The server pushes every ~500 ms; this long without an event means the stream stalled. */
export const STALE_MS = 5000;

/** Pure update step, exported for tests: appends new ticks and drops tickers no longer priced. */
export function applyTick(buffers: Buffers, payload: PriceMap, cap = MAIN_CHART_CAP): void {
  for (const [ticker, tick] of Object.entries(payload)) {
    const buf = buffers.get(ticker) ?? [];
    const last = buf[buf.length - 1];
    if (!last || tick.timestamp > last.time) {
      pushCapped(buf, { time: tick.timestamp, value: tick.price }, cap);
      buffers.set(ticker, buf);
    }
  }
  for (const ticker of [...buffers.keys()]) {
    if (!(ticker in payload)) buffers.delete(ticker);
  }
}

export function usePriceStream(url = "/api/stream/prices") {
  const [prices, setPrices] = useState<PriceMap>({});
  const [status, setStatus] = useState<ConnectionStatus>("reconnecting");
  const buffers = useRef<Buffers>(new Map());

  useEffect(() => {
    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let closed = false;
    let lastEvent = Date.now();

    const connect = () => {
      lastEvent = Date.now();
      es = new EventSource(url);
      es.onopen = () => setStatus("connected");
      es.onmessage = (ev) => {
        let payload: PriceMap;
        try {
          payload = JSON.parse(ev.data);
        } catch {
          return;
        }
        lastEvent = Date.now();
        applyTick(buffers.current, payload);
        setPrices(payload);
        setStatus("connected");
      };
      es.onerror = () => {
        if (!es || closed) return;
        if (es.readyState === EventSource.CLOSED) {
          // The browser gave up (e.g. a non-200 reply); retry ourselves.
          setStatus("disconnected");
          es.close();
          retry = setTimeout(() => {
            retry = null;
            connect();
          }, RECONNECT_MS);
        } else {
          setStatus("reconnecting"); // EventSource retries on its own
        }
      };
    };
    connect();

    // Watchdog: a connection that is "open" but silent (e.g. a dead proxy) is reopened.
    const watchdog = setInterval(() => {
      if (!es || retry || Date.now() - lastEvent < STALE_MS) return;
      setStatus("reconnecting");
      es.close();
      connect();
    }, 1000);

    return () => {
      closed = true;
      clearInterval(watchdog);
      if (retry) clearTimeout(retry);
      es?.close();
    };
  }, [url]);

  return { prices, status, buffers: buffers.current };
}
