"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import { fmtPrice, fmtQty } from "@/lib/format";
import type { ChatAction, ChatMessage } from "@/lib/types";

export function ActionResult({ action }: { action: ChatAction }) {
  const ok = action.status === "executed";
  const label =
    action.type === "trade"
      ? `${action.side === "buy" ? "Buy" : "Sell"} ${fmtQty(action.quantity)} ${action.ticker}`
      : `${action.action === "add" ? "Add" : "Remove"} ${action.ticker} ${action.action === "add" ? "to" : "from"} watchlist`;
  const detail = ok
    ? action.type === "trade" && action.price != null
      ? `filled @ ${fmtPrice(action.price)}`
      : "done"
    : action.error;
  return (
    <li
      data-testid="chat-action"
      data-status={action.status}
      className={`flex items-start gap-1.5 rounded border px-2 py-1 font-mono text-[11px] ${
        ok ? "border-up/40 bg-up/10 text-up" : "border-down/40 bg-down/10 text-down"
      }`}
    >
      <span aria-hidden>{ok ? "✓" : "✕"}</span>
      <span>
        <span className="font-semibold">{label}</span> — {detail}
      </span>
    </li>
  );
}

function Bubble({ m }: { m: ChatMessage }) {
  const user = m.role === "user";
  return (
    <div className={`flex flex-col ${user ? "items-end" : "items-start"}`} data-testid={`chat-msg-${m.role}`}>
      <div
        className={`max-w-[92%] whitespace-pre-wrap rounded-lg px-3 py-2 text-[13px] leading-snug ${
          user ? "bg-primary/20 text-text" : "border border-edge bg-panel-2 text-text"
        }`}
      >
        {m.content}
      </div>
      {!!m.actions?.length && (
        <ul className="mt-1 flex max-w-[92%] flex-col gap-1">
          {m.actions.map((a, i) => (
            <ActionResult key={i} action={a} />
          ))}
        </ul>
      )}
    </div>
  );
}

interface Props {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (text: string) => void;
  collapsed: boolean;
  onToggle: () => void;
}

export default function ChatPanel({ messages, loading, onSend, collapsed, onToggle }: Props) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, loading]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t || loading) return;
    onSend(t);
    setText("");
  };

  if (collapsed) {
    return (
      <aside className="flex w-10 shrink-0 flex-col items-center border-l border-edge bg-panel py-3">
        <button
          type="button"
          onClick={onToggle}
          aria-label="Open AI chat"
          data-testid="chat-toggle"
          className="text-[11px] font-semibold uppercase tracking-[0.2em] text-accent [writing-mode:vertical-rl]"
        >
          AI Copilot ◂
        </button>
      </aside>
    );
  }

  return (
    <aside className="flex h-[520px] w-full shrink-0 flex-col border-t border-edge bg-panel lg:h-auto lg:w-[340px] lg:border-t-0 lg:border-l xl:w-[380px]" data-testid="chat-panel">
      <header className="flex items-center justify-between border-b border-edge px-3 py-2">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent">AI Copilot</h2>
        <button
          type="button"
          onClick={onToggle}
          aria-label="Collapse AI chat"
          data-testid="chat-toggle"
          className="text-xs text-muted hover:text-text"
        >
          ▸
        </button>
      </header>
      <div className="scroll-thin flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-3 py-3" data-testid="chat-log">
        {messages.length === 0 && !loading && (
          <p className="text-xs leading-relaxed text-muted">
            Ask FinAlly about your portfolio, or tell it to trade — e.g. “buy 5 NVDA” or “add PYPL to my watchlist”.
          </p>
        )}
        {messages.map((m) => (
          <Bubble key={m.id} m={m} />
        ))}
        {loading && (
          <div className="flex items-center gap-1.5 text-xs text-muted" data-testid="chat-loading" role="status">
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent" />
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:120ms]" />
            <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:240ms]" />
            <span className="ml-1">Thinking…</span>
          </div>
        )}
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t border-edge p-3">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Message FinAlly…"
          aria-label="Chat message"
          data-testid="chat-input"
          className="min-w-0 flex-1 rounded border border-edge bg-bg px-2.5 py-1.5 text-[13px] placeholder:text-muted focus:border-primary focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading || !text.trim()}
          data-testid="chat-send"
          className="rounded bg-secondary px-3 py-1.5 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </aside>
  );
}
