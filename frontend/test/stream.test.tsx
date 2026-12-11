import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { STALE_MS, usePriceStream } from "@/lib/usePriceStream";

class FakeEventSource {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 2;
  static instances: FakeEventSource[] = [];
  readyState = FakeEventSource.CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeEventSource.instances.push(this);
  }
  close() {
    this.closed = true;
    this.readyState = FakeEventSource.CLOSED;
  }
}

describe("usePriceStream", () => {
  beforeEach(() => {
    FakeEventSource.instances = [];
    vi.stubGlobal("EventSource", FakeEventSource);
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("tracks prices and connection status, and reconnects after a hard close", () => {
    const { result, unmount } = renderHook(() => usePriceStream());
    const es = FakeEventSource.instances[0];
    expect(es.url).toBe("/api/stream/prices");
    expect(result.current.status).toBe("reconnecting");

    act(() => es.onopen?.());
    expect(result.current.status).toBe("connected");

    const payload = { AAPL: { ticker: "AAPL", price: 190, previous_price: 189, session_open: 189, change_pct: 0.5, direction: "up", timestamp: 5 } };
    act(() => es.onmessage?.({ data: JSON.stringify(payload) }));
    expect(result.current.prices.AAPL.price).toBe(190);
    expect(result.current.buffers.get("AAPL")).toHaveLength(1);

    act(() => es.onerror?.()); // still CONNECTING: the browser retries
    expect(result.current.status).toBe("reconnecting");

    es.readyState = FakeEventSource.CLOSED;
    act(() => es.onerror?.());
    expect(result.current.status).toBe("disconnected");
    act(() => vi.advanceTimersByTime(3000));
    expect(FakeEventSource.instances).toHaveLength(2);

    unmount();
    expect(FakeEventSource.instances[1].closed).toBe(true);
  });

  it("reopens a stream that stays silent past STALE_MS", () => {
    const { result } = renderHook(() => usePriceStream());
    const es = FakeEventSource.instances[0];
    act(() => {
      es.readyState = FakeEventSource.OPEN;
      es.onopen?.();
    });
    expect(result.current.status).toBe("connected");
    act(() => vi.advanceTimersByTime(STALE_MS + 1000));
    expect(es.closed).toBe(true);
    expect(FakeEventSource.instances).toHaveLength(2);
    expect(result.current.status).toBe("reconnecting");
  });
});
