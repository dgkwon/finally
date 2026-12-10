import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// No artificial delay between keystrokes, so slow machines do not hit test timeouts.
const user = () => userEvent.setup({ delay: null });
import { ChatPanel } from "@/components/ChatPanel";
import { chatFixture } from "./fixtures";

const base = { messages: chatFixture, loading: false, onSend: vi.fn(), open: true, onToggle: vi.fn() };

describe("ChatPanel", () => {
  it("renders user and assistant messages with roles", () => {
    render(<ChatPanel {...base} />);
    const msgs = screen.getAllByTestId("chat-message");
    expect(msgs).toHaveLength(2);
    expect(msgs[0]).toHaveAttribute("data-role", "user");
    expect(msgs[1]).toHaveAttribute("data-role", "assistant");
  });

  it("shows executed and failed action results inline", () => {
    render(<ChatPanel {...base} />);
    const actions = screen.getAllByTestId("chat-action");
    expect(actions).toHaveLength(3);
    expect(actions[0]).toHaveAttribute("data-status", "executed");
    expect(actions[0]).toHaveTextContent("Buy 5 NVDA filled at $875.20");
    expect(actions[1]).toHaveAttribute("data-status", "failed");
    expect(actions[1]).toHaveTextContent("Insufficient shares: hold 0");
    expect(actions[2]).toHaveTextContent("Add PYPL to watchlist");
  });

  it("shows the loading indicator while waiting", () => {
    const { rerender } = render(<ChatPanel {...base} />);
    expect(screen.queryByTestId("chat-loading")).not.toBeInTheDocument();
    rerender(<ChatPanel {...base} loading />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-send")).toBeDisabled();
  });

  it("sends the trimmed message and clears the input", async () => {
    const onSend = vi.fn();
    render(<ChatPanel {...base} messages={[]} onSend={onSend} />);
    const input = screen.getByTestId("chat-input");
    await user().type(input, "  buy 1 AAPL  {enter}");
    expect(onSend).toHaveBeenCalledWith("buy 1 AAPL");
    expect(input).toHaveValue("");
  });

  it("collapses to a narrow rail", async () => {
    const onToggle = vi.fn();
    render(<ChatPanel {...base} open={false} onToggle={onToggle} />);
    expect(screen.getByTestId("chat-panel")).toHaveAttribute("data-open", "false");
    await user().click(screen.getByRole("button", { name: "Open assistant" }));
    expect(onToggle).toHaveBeenCalled();
  });
});
