import { act, render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ChatPanel from "@/components/ChatPanel";
import Header from "@/components/Header";
import PositionsTable from "@/components/PositionsTable";
import Watchlist, { WatchlistRow } from "@/components/Watchlist";
import type { ChatMessage, PriceTick, WatchlistItem } from "@/lib/types";

const item = (ticker: string): WatchlistItem => ({
  ticker, price: 100, session_open: 100, change_pct: 0, added_at: "2026-12-11T00:00:00Z",
});
const tick = (price: number, timestamp = 1): PriceTick => ({
  ticker: "AAPL", price, previous_price: price, session_open: 100, change_pct: price - 100, direction: "flat", timestamp,
});

function Row({ price }: { price: number }) {
  return (
    <table>
      <tbody>
        <WatchlistRow item={item("AAPL")} tick={tick(price)} history={[]} selected={false} onSelect={() => {}} onRemove={() => {}} />
      </tbody>
    </table>
  );
}

describe("price flash", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("flashes up/down on a changed price, not on a repeated one, and fades after 500 ms", () => {
    const { rerender } = render(<Row price={100} />);
    const cell = screen.getByTestId("price-AAPL");
    expect(cell).not.toHaveAttribute("data-flash");

    rerender(<Row price={101} />);
    expect(cell).toHaveAttribute("data-flash", "up");
    expect(cell).toHaveClass("flash-up");
    act(() => vi.advanceTimersByTime(500));
    expect(cell).not.toHaveAttribute("data-flash");

    rerender(<Row price={101} />); // unchanged (e.g. Massive re-send): no flash
    expect(cell).not.toHaveAttribute("data-flash");

    rerender(<Row price={99.5} />);
    expect(cell).toHaveAttribute("data-flash", "down");
  });
});

describe("Watchlist", () => {
  it("renders rows from the watchlist (not SSE keys), with SSE prices", () => {
    render(
      <Watchlist
        items={[item("AAPL")]}
        prices={{ AAPL: tick(123.45), TSLA: { ...tick(1), ticker: "TSLA" } }}
        histories={{ AAPL: [1, 2, 3] }}
        selected="AAPL"
        onSelect={() => {}}
        onAdd={async () => {}}
        onRemove={async () => {}}
      />,
    );
    expect(screen.getByTestId("price-AAPL")).toHaveTextContent("123.45");
    expect(screen.queryByTestId("watch-row-TSLA")).toBeNull();
    expect(screen.getByTestId("sparkline").querySelector("polyline")).not.toBeNull();
  });

  it("adds and removes tickers and shows API errors inline", async () => {
    const onAdd = vi.fn().mockRejectedValueOnce(new Error("Invalid ticker: 123")).mockResolvedValue(undefined);
    const onRemove = vi.fn().mockResolvedValue(undefined);
    const onSelect = vi.fn();
    render(
      <Watchlist items={[item("AAPL")]} prices={{}} histories={{}} selected={null}
        onSelect={onSelect} onAdd={onAdd} onRemove={onRemove} />,
    );
    const user = userEvent.setup();
    await user.type(screen.getByTestId("watch-add-input"), "123");
    await user.click(screen.getByTestId("watch-add-button"));
    expect(await screen.findByTestId("watch-error")).toHaveTextContent("Invalid ticker: 123");
    await user.clear(screen.getByTestId("watch-add-input"));
    await user.type(screen.getByTestId("watch-add-input"), "pypl");
    await user.click(screen.getByTestId("watch-add-button"));
    await waitFor(() => expect(onAdd).toHaveBeenLastCalledWith("pypl"));
    await user.click(screen.getByTestId("remove-AAPL"));
    expect(onRemove).toHaveBeenCalledWith("AAPL");
    expect(onSelect).not.toHaveBeenCalled(); // remove click doesn't select the row
  });
});

describe("ChatPanel", () => {
  const messages: ChatMessage[] = [
    { id: "1", role: "user", content: "buy 5 NVDA", actions: null, created_at: "" },
    {
      id: "2", role: "assistant", content: "Placing a buy for 5 NVDA", created_at: "",
      actions: [
        { type: "trade", ticker: "NVDA", side: "buy", quantity: 5, status: "executed", price: 875.2 },
        { type: "trade", ticker: "TSLA", side: "sell", quantity: 3, status: "failed", error: "Insufficient shares: hold 0" },
        { type: "watchlist", ticker: "PYPL", action: "add", status: "executed" },
      ],
    },
  ];

  it("renders messages with inline executed and failed action results", () => {
    render(<ChatPanel messages={messages} loading={false} onSend={() => {}} collapsed={false} onToggle={() => {}} />);
    const actions = screen.getAllByTestId("chat-action");
    expect(actions).toHaveLength(3);
    expect(actions[0]).toHaveAttribute("data-status", "executed");
    expect(actions[0]).toHaveTextContent("Buy 5 NVDA — filled @ 875.20");
    expect(actions[1]).toHaveAttribute("data-status", "failed");
    expect(actions[1]).toHaveTextContent("Insufficient shares: hold 0");
    expect(actions[2]).toHaveTextContent("Add PYPL to watchlist");
  });

  it("shows a loading indicator and sends trimmed input", async () => {
    const onSend = vi.fn();
    const { rerender } = render(<ChatPanel messages={[]} loading={false} onSend={onSend} collapsed={false} onToggle={() => {}} />);
    fireEvent.change(screen.getByTestId("chat-input"), { target: { value: "  hello  " } });
    fireEvent.click(screen.getByTestId("chat-send"));
    expect(onSend).toHaveBeenCalledWith("hello");
    rerender(<ChatPanel messages={[]} loading onSend={onSend} collapsed={false} onToggle={() => {}} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-send")).toBeDisabled();
  });
});

describe("Header and positions", () => {
  it("shows totals and the connection status", () => {
    render(<Header totalValue={10007.4} cash={8095} pnl={7.4} status="reconnecting" />);
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,007.40");
    expect(screen.getByTestId("cash-balance")).toHaveTextContent("$8,095.00");
    expect(screen.getByTestId("connection-dot")).toHaveAttribute("data-status", "reconnecting");
  });

  it("renders a positions row", () => {
    render(
      <PositionsTable
        positions={[{ ticker: "AAPL", quantity: 10, avg_cost: 190.5, current_price: 191.24, market_value: 1912.4, unrealized_pnl: 7.4, unrealized_pnl_pct: 0.388 }]}
      />,
    );
    const row = screen.getByTestId("position-AAPL");
    expect(row).toHaveTextContent("190.50");
    expect(row).toHaveTextContent("+$7.40");
    expect(row).toHaveTextContent("+0.39%");
  });
});
