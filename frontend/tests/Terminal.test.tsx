import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Terminal } from "@/components/Terminal";
import type { Portfolio } from "@/lib/types";
import { chatFixture, portfolioFixture, tick, watchlistFixture } from "./fixtures";

// Lightweight Charts needs a real canvas; replace it with a recording stub.
const chartCalls = vi.hoisted(() => ({ setData: [] as unknown[], update: [] as unknown[] }));
vi.mock("lightweight-charts", () => {
  const series = {
    setData: (d: unknown) => chartCalls.setData.push(d),
    update: (p: unknown) => chartCalls.update.push(p),
  };
  return {
    ColorType: { Solid: "solid" },
    AreaSeries: "Area",
    BaselineSeries: "Baseline",
    createChart: () => ({
      addSeries: () => series,
      remove: () => {},
      timeScale: () => ({ fitContent: () => {} }),
    }),
  };
});

class MockEventSource {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 2;
  static last: MockEventSource | null = null;
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    MockEventSource.last = this;
  }
  close() {
    this.readyState = 2;
  }
  emit(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) } as MessageEvent);
  }
}

// The hook's silence watchdog may replace the EventSource on a slow machine,
// so always drive the newest instance.
const latestSource = () => MockEventSource.last!;

async function renderLoaded() {
  render(<Terminal />);
  await waitFor(() => expect(screen.getByTestId("cash-balance")).toHaveAttribute("data-value", "8095"));
}

/** Fill the trade bar synchronously (no per-keystroke timers to slow down under load). */
function fillTrade(ticker: string, qty: string) {
  fireEvent.change(screen.getByTestId("trade-ticker"), { target: { value: ticker } });
  fireEvent.change(screen.getByTestId("trade-quantity"), { target: { value: qty } });
}

let portfolio: Portfolio;
let fetchMock: ReturnType<typeof vi.fn>;

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

beforeEach(() => {
  portfolio = structuredClone(portfolioFixture);
  chartCalls.setData.length = 0;
  chartCalls.update.length = 0;
  vi.stubGlobal("EventSource", MockEventSource);
  fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/portfolio") return json(portfolio);
    if (url === "/api/watchlist" && method === "GET") return json(watchlistFixture);
    if (url === "/api/portfolio/history")
      return json([
        { total_value: 10000, recorded_at: "2026-11-28T14:00:00.100Z" },
        { total_value: 10005, recorded_at: "2026-11-28T14:00:00.900Z" },
        { total_value: 10007, recorded_at: "2026-11-28T14:00:30Z" },
      ]);
    if (url === "/api/chat/history") return json(chatFixture);
    if (url === "/api/portfolio/trade") {
      const body = JSON.parse(String(init?.body));
      if (body.side === "sell") return json({ detail: "Insufficient shares: hold 0" }, 400);
      portfolio = { ...portfolio, cash_balance: portfolio.cash_balance - 190 };
      return json({
        trade: { id: "t1", ticker: "AAPL", side: "buy", quantity: 1, price: 190, executed_at: "2026-11-28T14:01:00Z" },
        portfolio,
      });
    }
    return json({ detail: "not found" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Terminal", () => {
  it("loads portfolio, watchlist, history and chat on mount", async () => {
    await renderLoaded();
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,007.40");
    expect(screen.getByTestId("watchlist-row-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("position-row-AAPL")).toBeInTheDocument();
    expect(screen.getAllByTestId("chat-message")).toHaveLength(2);
    // Two snapshots in the same second are de-duplicated.
    await waitFor(() => expect(screen.getByTestId("pnl-chart")).toHaveAttribute("data-points", "2"));
    expect(screen.getByTestId("main-chart")).toHaveAttribute("data-ticker", "AAPL");
  });

  it("goes live on SSE messages and revalues the portfolio between fetches", async () => {
    await renderLoaded();
    expect(latestSource().url).toBe("/api/stream/prices");
    act(() => {
      const es = latestSource();
      es.onopen?.();
      es.emit({ AAPL: tick("AAPL", 200, 10, 189.5), TSLA: tick("TSLA", 250, 10) });
    });
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
    // 8095 cash + 10 AAPL × 200
    expect(Number(screen.getByTestId("total-value").getAttribute("data-value"))).toBeCloseTo(10095);
    expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-value", "200");
    // Held-but-unwatched tickers from SSE do not create watchlist rows.
    expect(screen.queryByTestId("watchlist-row-TSLA")).not.toBeInTheDocument();
    expect(chartCalls.update).toContainEqual({ time: 10, value: 200 });

    act(() => latestSource().onerror?.());
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "reconnecting");
  });

  it("drops the stream when the browser goes offline and reconnects when back", async () => {
    await renderLoaded();
    let first!: MockEventSource;
    act(() => {
      first = latestSource();
      first.onopen?.();
    });
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "disconnected");
    expect(first.readyState).toBe(MockEventSource.CLOSED);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "reconnecting");
    const second = MockEventSource.last!;
    expect(second).not.toBe(first);
    act(() => second.onopen?.());
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
  });

  it("executes a trade and re-fetches portfolio and watchlist", async () => {
    await renderLoaded();
    fetchMock.mockClear();
    fillTrade("AAPL", "1");
    fireEvent.click(screen.getByTestId("trade-buy"));
    await waitFor(() => expect(screen.getByTestId("cash-balance")).toHaveAttribute("data-value", "7905"));
    await waitFor(() => {
      const urls = fetchMock.mock.calls.map((c) => c[0]);
      expect(urls).toContain("/api/portfolio");
      expect(urls).toContain("/api/watchlist");
      expect(urls).toContain("/api/portfolio/history");
    });
    expect(screen.queryByTestId("trade-error")).not.toBeInTheDocument();
  });

  it("shows the API detail inline when a trade fails", async () => {
    await renderLoaded();
    fillTrade("NFLX", "1");
    fireEvent.click(screen.getByTestId("trade-sell"));
    expect(await screen.findByTestId("trade-error")).toHaveTextContent("Insufficient shares: hold 0");
  });
});
