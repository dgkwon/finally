import { describe, expect, it } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { PriceCell } from "@/components/PriceCell";

describe("PriceCell flash", () => {
  it("does not flash on first render", () => {
    render(<PriceCell ticker="AAPL" price={190} />);
    expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-flash", "");
    expect(screen.getByTestId("price-AAPL")).toHaveTextContent("190.00");
  });

  it("flashes up when the price rises and down when it falls", () => {
    const { rerender } = render(<PriceCell ticker="AAPL" price={190} />);
    rerender(<PriceCell ticker="AAPL" price={191} />);
    const el = screen.getByTestId("price-AAPL");
    expect(el).toHaveAttribute("data-flash", "up");
    expect(el.className).toMatch(/flash-up-/);
    rerender(<PriceCell ticker="AAPL" price={189} />);
    expect(el).toHaveAttribute("data-flash", "down");
    expect(el.className).toMatch(/flash-down-/);
  });

  it("does not flash when an event re-sends an unchanged price", () => {
    const { rerender } = render(<PriceCell ticker="AAPL" price={190} />);
    rerender(<PriceCell ticker="AAPL" price={190} />);
    expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-flash", "");
  });

  it("clears the flash after the animation", async () => {
    const { rerender } = render(<PriceCell ticker="AAPL" price={190} />);
    rerender(<PriceCell ticker="AAPL" price={191} />);
    await waitFor(() => expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-flash", ""), {
      timeout: 5000,
    });
  });
});
