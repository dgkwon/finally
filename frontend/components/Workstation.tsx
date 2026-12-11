"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { SPARKLINE_CAP } from "@/lib/chart";
import { livePortfolio } from "@/lib/portfolio";
import type { ChatMessage, Portfolio, Snapshot, WatchlistItem } from "@/lib/types";
import { usePriceStream } from "@/lib/usePriceStream";
import ChatPanel from "./ChatPanel";
import Header from "./Header";
import Heatmap from "./Heatmap";
import MainChart from "./MainChart";
import PnlChart from "./PnlChart";
import PositionsTable from "./PositionsTable";
import TradeBar from "./TradeBar";
import Watchlist from "./Watchlist";

const HISTORY_REFRESH_MS = 30_000;

export default function Workstation() {
  const { prices, status, buffers } = usePriceStream();
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const refreshPortfolio = useCallback(async () => {
    const [p, w] = await Promise.all([api.portfolio(), api.watchlist()]);
    setPortfolio(p);
    setWatchlist(w);
  }, []);
  const refreshHistory = useCallback(async () => setHistory(await api.history()), []);

  // Initial load, then the P&L history every 30 s (the snapshot cadence).
  useEffect(() => {
    Promise.all([refreshPortfolio(), refreshHistory(), api.chatHistory().then(setMessages)])
      .then(() => setLoadError(null))
      .catch((e) => setLoadError(`Could not load data: ${(e as Error).message}`));
    const id = setInterval(() => refreshHistory().catch(() => {}), HISTORY_REFRESH_MS);
    return () => clearInterval(id);
  }, [refreshPortfolio, refreshHistory]);

  // Default selection: first watchlist ticker.
  useEffect(() => {
    if (!selected && watchlist.length) setSelected(watchlist[0].ticker);
  }, [selected, watchlist]);

  const live = useMemo(() => (portfolio ? livePortfolio(portfolio, prices) : null), [portfolio, prices]);

  // Sparkline series: recomputed on each SSE event from the capped buffers.
  const sparklines = useMemo(() => {
    const out: Record<string, number[]> = {};
    for (const w of watchlist) {
      out[w.ticker] = (buffers.get(w.ticker) ?? []).slice(-SPARKLINE_CAP).map((p) => p.value);
    }
    return out;
  }, [watchlist, prices, buffers]);

  const afterChange = useCallback(
    async (traded: boolean) => {
      await Promise.all([refreshPortfolio(), traded ? refreshHistory() : Promise.resolve()]).catch(() => {});
    },
    [refreshPortfolio, refreshHistory],
  );

  const trade = useCallback(
    async (ticker: string, quantity: number, side: "buy" | "sell") => {
      const res = await api.trade(ticker, quantity, side);
      setPortfolio(res.portfolio);
      await afterChange(true);
      return res.trade;
    },
    [afterChange],
  );

  const addTicker = useCallback(
    async (t: string) => {
      const item = await api.addTicker(t);
      setSelected(item.ticker);
      await afterChange(false);
    },
    [afterChange],
  );

  const removeTicker = useCallback(
    async (t: string) => {
      await api.removeTicker(t);
      if (selected === t) setSelected(null);
      await afterChange(false);
    },
    [afterChange, selected],
  );

  const sendChat = useCallback(
    async (text: string) => {
      const pending: ChatMessage = {
        id: `local-${Date.now()}`,
        role: "user",
        content: text,
        actions: null,
        created_at: new Date().toISOString(),
      };
      setMessages((m) => [...m, pending]);
      setChatLoading(true);
      try {
        const reply = await api.chat(text);
        setMessages((m) => [...m, reply]);
        if (reply.actions?.length) {
          await afterChange(reply.actions.some((a) => a.type === "trade" && a.status === "executed"));
        }
      } catch (e) {
        setMessages((m) => [
          ...m,
          {
            id: `local-err-${Date.now()}`,
            role: "assistant",
            content: `Message failed: ${(e as Error).message}`,
            actions: [],
            created_at: new Date().toISOString(),
          },
        ]);
      } finally {
        setChatLoading(false);
      }
    },
    [afterChange],
  );

  return (
    <div className="flex min-h-screen flex-col lg:h-screen">
      <Header
        totalValue={live?.total_value ?? null}
        cash={live?.cash_balance ?? null}
        pnl={live?.unrealized_pnl ?? null}
        status={status}
      />
      {loadError && (
        <div role="alert" className="border-b border-down/40 bg-down/10 px-4 py-1.5 text-xs text-down">
          {loadError}
        </div>
      )}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside className="flex max-h-[420px] w-full shrink-0 flex-col border-b border-edge bg-panel lg:max-h-none lg:w-[310px] lg:border-r lg:border-b-0">
          <Watchlist
            items={watchlist}
            prices={prices}
            histories={sparklines}
            selected={selected}
            onSelect={setSelected}
            onAdd={addTicker}
            onRemove={removeTicker}
          />
        </aside>
        <main className="flex min-h-0 min-w-0 flex-1 flex-col bg-panel">
          <TradeBar defaultTicker={selected} onTrade={trade} />
          <div className="flex min-h-[260px] flex-[5] flex-col">
            <MainChart ticker={selected} tick={selected ? prices[selected] : undefined} buffers={buffers} />
          </div>
          <div className="grid min-h-[220px] flex-[4] grid-cols-1 border-t border-edge md:grid-cols-2">
            <div className="flex min-h-[200px] flex-col border-edge md:border-r">
              <Heatmap positions={live?.positions ?? []} onSelect={setSelected} />
            </div>
            <div className="flex min-h-[200px] flex-col border-t border-edge md:border-t-0">
              <PnlChart history={history} />
            </div>
          </div>
          <div className="flex min-h-[150px] flex-[3] flex-col border-t border-edge">
            <PositionsTable positions={live?.positions ?? []} onSelect={setSelected} />
          </div>
        </main>
        <ChatPanel
          messages={messages}
          loading={chatLoading}
          onSend={sendChat}
          collapsed={chatCollapsed}
          onToggle={() => setChatCollapsed((c) => !c)}
        />
      </div>
    </div>
  );
}
