"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { fmtQty, fmtUsd } from "@/lib/format";
import type { ChatAction, ChatMessage } from "@/lib/types";

interface Props {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (message: string) => void;
  open: boolean;
  onToggle: () => void;
}

export function describeAction(a: ChatAction): string {
  if (a.type === "trade") {
    const verb = a.side === "buy" ? "Buy" : "Sell";
    const base = `${verb} ${fmtQty(a.quantity)} ${a.ticker}`;
    if (a.status === "executed") return `${base} filled${a.price != null ? ` at ${fmtUsd(a.price)}` : ""}`;
    return `${base} failed: ${a.error ?? "unknown error"}`;
  }
  const base = a.action === "add" ? `Add ${a.ticker} to watchlist` : `Remove ${a.ticker} from watchlist`;
  return a.status === "executed" ? `${base}: done` : `${base} failed: ${a.error ?? "unknown error"}`;
}

function ActionResult({ action }: { action: ChatAction }) {
  const ok = action.status === "executed";
  return (
    <li
      data-testid="chat-action"
      data-status={action.status}
      className={`flex items-start gap-1.5 rounded-sm border-l-2 px-2 py-1 text-xs ${
        ok ? "border-up bg-up/10 text-up" : "border-down bg-down/10 text-down"
      }`}
    >
      <span aria-hidden="true">{ok ? "✓" : "✕"}</span>
      <span>{describeAction(action)}</span>
    </li>
  );
}

export function ChatPanel({ messages, loading, onSend, open, onToggle }: Props) {
  const [draft, setDraft] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, loading, open]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || loading) return;
    onSend(text);
    setDraft("");
  };

  if (!open) {
    return (
      <aside data-testid="chat-panel" data-open="false" className="panel flex w-10 flex-col items-center py-2">
        <button
          type="button"
          onClick={onToggle}
          aria-label="Open assistant"
          aria-expanded={false}
          className="focus-ring rounded px-1 py-2 text-xs text-accent [writing-mode:vertical-rl]"
        >
          Assistant
        </button>
      </aside>
    );
  }

  return (
    <aside data-testid="chat-panel" data-open="true" className="panel flex min-h-0 w-full flex-col lg:w-[360px]">
      <header className="panel-head">
        <h2>
          <span className="text-accent">FinAlly</span> assistant
        </h2>
        <button
          type="button"
          onClick={onToggle}
          aria-label="Collapse assistant"
          aria-expanded={true}
          className="focus-ring rounded px-1 text-muted hover:text-fg"
        >
          »
        </button>
      </header>
      <div ref={scrollRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-3 py-3" aria-live="polite">
        {messages.length === 0 && !loading && (
          <div className="space-y-2 text-sm text-muted">
            <p>Ask about your portfolio, or tell me what to trade.</p>
            <p className="text-xs">Try “How concentrated am I?” or “Buy 5 NVDA”.</p>
          </div>
        )}
        {messages.map((m) => (
          <div
            key={m.id}
            data-testid="chat-message"
            data-role={m.role}
            className={m.role === "user" ? "ml-8 flex justify-end" : "mr-4"}
          >
            <div
              className={
                m.role === "user"
                  ? "rounded-md bg-blue/15 px-2.5 py-1.5 text-sm text-fg"
                  : "text-sm leading-relaxed text-fg"
              }
            >
              <p className="whitespace-pre-wrap">{m.content}</p>
              {m.actions && m.actions.length > 0 && (
                <ul className="mt-1.5 space-y-1">
                  {m.actions.map((a, i) => (
                    <ActionResult key={i} action={a} />
                  ))}
                </ul>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div data-testid="chat-loading" role="status" className="flex items-center gap-1.5 text-sm text-muted">
            <span className="typing-dot" />
            <span className="typing-dot [animation-delay:150ms]" />
            <span className="typing-dot [animation-delay:300ms]" />
            <span className="ml-1">Thinking</span>
          </div>
        )}
      </div>
      <form onSubmit={submit} className="flex gap-1.5 border-t border-line p-2">
        <input
          data-testid="chat-input"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Message FinAlly"
          aria-label="Message the assistant"
          className="field min-w-0 flex-1"
        />
        <button data-testid="chat-send" type="submit" disabled={loading || !draft.trim()} className="btn btn-purple">
          Send
        </button>
      </form>
    </aside>
  );
}
