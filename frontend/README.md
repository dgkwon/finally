# FinAlly frontend

Next.js (App Router, TypeScript, Tailwind v4) single page, exported statically for FastAPI to serve.

- `npm run dev` — dev server on :3000; `/api/*` is proxied to the backend on :8000 (compression is off in dev so SSE is not buffered).
- `npm run build` — static export to `out/` (copied to `backend/static` in the Docker image).
- `npm test` — Vitest + React Testing Library, non-interactive.
- `npm run lint` — ESLint.

Layout: `components/Terminal.tsx` owns page state; `lib/usePriceStream.ts` owns the EventSource,
connection status and the capped sparkline / chart buffers; `lib/api.ts` wraps the Section 8 endpoints.
The `data-testid` contract is in `planning/TEAM.md`.
