import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// No artificial delay between keystrokes, so slow machines do not hit test timeouts.
const user = () => userEvent.setup({ delay: null });
import { Watchlist } from "@/components/Watchlist";
import { tick, watchlistFixture } from "./fixtures";

function setup(overrides: Partial<React.ComponentProps<typeof Watchlist>> = {}) {
  const props: React.ComponentProps<typeof Watchlist> = {
    entries: watchlistFixture,
    prices: {},
    sparks: {},
    selected: "AAPL",
    onSelect: vi.fn(),
    onAdd: vi.fn().mockResolvedValue(undefined),
    onRemove: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
  render(<Watchlist {...props} />);
  return props;
}

describe("Watchlist", () => {
  it("renders rows from the watchlist, not from every SSE key", () => {
    setup({ prices: { AAPL: tick("AAPL", 191, 1, 189.5), TSLA: tick("TSLA", 250) } });
    expect(screen.getByTestId("watchlist-row-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("watchlist-row-MSFT")).toBeInTheDocument();
    expect(screen.queryByTestId("watchlist-row-TSLA")).not.toBeInTheDocument();
  });

  it("prefers live SSE prices and change % over the REST snapshot", () => {
    setup({ prices: { AAPL: tick("AAPL", 191, 1, 189.5) } });
    expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-value", "191");
    expect(Number(screen.getByTestId("change-AAPL").getAttribute("data-value"))).toBeCloseTo(0.7916, 3);
    // MSFT has no live price yet: falls back to the REST value.
    expect(screen.getByTestId("price-MSFT")).toHaveAttribute("data-value", "410");
    expect(screen.getByTestId("change-MSFT")).toHaveTextContent("−0.49%");
  });

  it("adds a ticker and clears the input", async () => {
    const props = setup();
    const input = screen.getByTestId("watchlist-add-input");
    await user().type(input, "pypl");
    await user().click(screen.getByTestId("watchlist-add-button"));
    expect(props.onAdd).toHaveBeenCalledWith("pypl");
    await waitFor(() => expect(input).toHaveValue(""));
  });

  it("shows the API error inline when adding fails", async () => {
    setup({ onAdd: vi.fn().mockRejectedValue(new Error("Invalid ticker: 123")) });
    await user().type(screen.getByTestId("watchlist-add-input"), "123");
    await user().click(screen.getByTestId("watchlist-add-button"));
    expect(await screen.findByTestId("watchlist-error")).toHaveTextContent("Invalid ticker: 123");
  });

  it("removes a ticker without selecting the row", async () => {
    const props = setup();
    await user().click(screen.getByTestId("watchlist-remove-MSFT"));
    expect(props.onRemove).toHaveBeenCalledWith("MSFT");
    expect(props.onSelect).not.toHaveBeenCalled();
  });

  it("selects a ticker when its row is clicked", async () => {
    const props = setup();
    await user().click(screen.getByTestId("watchlist-row-MSFT"));
    expect(props.onSelect).toHaveBeenCalledWith("MSFT");
  });

  it("draws a sparkline from accumulated prices", () => {
    setup({ sparks: { AAPL: [1, 2, 3] } });
    const row = screen.getByTestId("watchlist-row-AAPL");
    expect(row.querySelector("polyline")).not.toBeNull();
  });
});
