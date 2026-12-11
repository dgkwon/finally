# FinAlly frontend

Next.js (App Router, TypeScript, Tailwind v4) built as a static export and served by the
FastAPI backend. It talks to the backend only through the PLAN.md §8 contract
(`/api/*` REST and the `/api/stream/prices` SSE stream).

```bash
npm install
npm run dev        # http://localhost:3000, /api proxied to http://localhost:8000
npm run build      # static export in out/ (copied to backend/static in Docker)
npm test           # Vitest + Testing Library
npm run typecheck
```

Layout: `app/` (single page), `components/` (Workstation container and panels),
`lib/` (API client, SSE hook, flash hook, chart/portfolio helpers, contract types), `test/`.

Charts: TradingView Lightweight Charts v5 (main chart, P&L), inline SVG sparklines,
`d3-hierarchy` treemap for the heatmap.
