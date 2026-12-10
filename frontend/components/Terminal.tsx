"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { recalcPortfolio } from "@/lib/portfolio";
import type { ChatMessage, Portfolio, Snapshot, WatchlistEntry } from "@/lib/types";
import { usePriceStream } from "@/lib/usePriceStream";
import { ChatPanel } from "./ChatPanel";
import { Header } from "./Header";
import { Heatmap } from "./Heatmap";
import { MainChart } from "./MainChart";
import { PnlChart } from "./PnlChart";
import { PositionsTable } from "./PositionsTable";
import { TradeBar } from "./TradeBar";
import { Watchlist } from "./Watchlist";

const HISTORY_REFRESH_MS = 30_000;

export function Terminal() {
  const { prices, status, sparks, chartBuffers } = usePriceStream();
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistEntry[]>([]);
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatOpen, setChatOpen] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [tradeTicker, setTradeTicker] = useState("");

  const refreshPortfolio = useCallback(async () => {
    try {
      setPortfolio(await api.getPortfolio());
    } catch {
      /* keep last known state; the stream indicator shows connectivity */
    }
  }, []);
  const refreshWatchlist = useCallback(async () => {
    try {
      setWatchlist(await api.getWatchlist());
    } catch {
      /* ignore */
    }
  }, []);
  const refreshHistory = useCallback(async () => {
    try {
      setHistory(await api.getHistory());
    } catch {
      /* ignore */
    }
  }, []);
  const refreshAll = useCallback(
    () => Promise.all([refreshPortfolio(), refreshWatchlist(), refreshHistory()]),
    [refreshPortfolio, refreshWatchlist, refreshHistory],
  );

  // Initial load + periodic P&L history refresh (matches the 30 s snapshot cadence).
  useEffect(() => {
    void refreshAll();
    api
      .getChatHistory()
      .then(setMessages)
      .catch(() => {});
    const id = setInterval(() => void refreshHistory(), HISTORY_REFRESH_MS);
    return () => clearInterval(id);
  }, [refreshAll, refreshHistory]);

  // Default the selection to the first watchlist symbol once it loads.
  const effectiveSelected = selected ?? watchlist[0]?.ticker ?? null;

  const select = useCallback((t: string) => {
    setSelected(t);
    setTradeTicker(t);
  }, []);

  const live = useMemo(() => (portfolio ? recalcPortfolio(portfolio, prices) : null), [portfolio, prices]);

  const handleTrade = useCallback(
    async (ticker: string, quantity: number, side: "buy" | "sell") => {
      const res = await api.trade(ticker, quantity, side);
      setPortfolio(res.portfolio);
      void refreshAll();
      return res.trade;
    },
    [refreshAll],
  );

  const handleAdd = useCallback(
    async (ticker: string) => {
      await api.addWatchlist(ticker);
      await Promise.all([refreshWatchlist(), refreshPortfolio()]);
    },
    [refreshWatchlist, refreshPortfolio],
  );

  const handleRemove = useCallback(
    async (ticker: string) => {
      await api.removeWatchlist(ticker);
      await Promise.all([refreshWatchlist(), refreshPortfolio()]);
      if (selected === ticker) setSelected(null);
    },
    [refreshWatchlist, refreshPortfolio, selected],
  );

  const handleSend = useCallback(
    async (text: string) => {
      const optimistic: ChatMessage = {
        id: `local-${Date.now()}`,
        role: "user",
        content: text,
        actions: null,
        created_at: new Date().toISOString(),
      };
      setMessages((m) => [...m, optimistic]);
      setChatLoading(true);
      try {
        const reply = await api.sendChat(text);
        setMessages((m) => [...m, reply]);
        if (reply.actions && reply.actions.length > 0) void refreshAll();
      } catch (err) {
        setMessages((m) => [
          ...m,
          {
            id: `local-err-${Date.now()}`,
            role: "assistant",
            content: `Message not delivered: ${errorMessage(err)}. Check the connection and send it again.`,
            actions: [],
            created_at: new Date().toISOString(),
          },
        ]);
      } finally {
        setChatLoading(false);
      }
    },
    [refreshAll],
  );

  const tradeLivePrice = prices[tradeTicker.trim().toUpperCase()]?.price;

  return (
    <div className="flex h-dvh min-h-[640px] flex-col">
      <Header
        totalValue={live?.total_value ?? null}
        cash={live?.cash_balance ?? null}
        unrealizedPnl={live?.unrealized_pnl ?? null}
        status={status}
      />
      <div className="flex min-h-0 flex-1 flex-col gap-1.5 p-1.5 lg:flex-row">
        <div className="flex min-h-[320px] flex-col *:flex-1 lg:w-[330px] lg:min-h-0 lg:shrink-0">
          <Watchlist
            entries={watchlist}
            prices={prices}
            sparks={sparks}
            selected={effectiveSelected}
            onSelect={select}
            onAdd={handleAdd}
            onRemove={handleRemove}
          />
        </div>

        <main className="grid min-h-0 min-w-0 flex-1 grid-rows-[minmax(260px,1.15fr)_auto_minmax(220px,1fr)] gap-1.5">
          <MainChart
            ticker={effectiveSelected}
            latest={effectiveSelected ? prices[effectiveSelected] : undefined}
            buffers={chartBuffers}
          />
          <TradeBar
            ticker={tradeTicker}
            onTickerChange={setTradeTicker}
            onTrade={handleTrade}
            livePrice={tradeLivePrice}
          />
          <div className="grid min-h-0 grid-cols-1 gap-1.5 md:grid-cols-2 xl:grid-cols-[1fr_1fr_1.25fr]">
            <Heatmap positions={live?.positions ?? []} onSelect={select} />
            <PnlChart history={history} />
            <div className="flex min-h-[200px] *:min-w-0 *:flex-1 md:col-span-2 xl:col-span-1">
              <PositionsTable positions={live?.positions ?? []} onSelect={select} />
            </div>
          </div>
        </main>

        <div className={`flex min-h-[360px] lg:min-h-0 ${chatOpen ? "lg:w-[360px]" : ""} lg:shrink-0`}>
          <ChatPanel
            messages={messages}
            loading={chatLoading}
            onSend={(t) => void handleSend(t)}
            open={chatOpen}
            onToggle={() => setChatOpen((o) => !o)}
          />
        </div>
      </div>
    </div>
  );
}
