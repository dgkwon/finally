# FinAlly — AI Trading Workstation

A visually stunning AI-powered trading workstation that streams live market data, simulates portfolio trading, and integrates an LLM chat assistant that can analyze positions and execute trades via natural language.

Built entirely by coding agents as a capstone project for an agentic AI coding course.

## Features

- **Live price streaming** via SSE with green/red flash animations
- **Simulated portfolio** — $10k virtual cash, market orders, instant fills
- **Portfolio visualizations** — heatmap (treemap), P&L chart, positions table
- **AI chat assistant** — analyzes holdings, suggests and auto-executes trades
- **Watchlist management** — track tickers manually or via AI
- **Dark terminal aesthetic** — Bloomberg-inspired, data-dense layout

## Architecture

Single Docker container serving everything on port 8000:

- **Frontend**: Next.js (static export) with TypeScript and Tailwind CSS
- **Backend**: FastAPI (Python/uv) with SSE streaming
- **Database**: SQLite with lazy initialization
- **AI**: LiteLLM → OpenRouter (Cerebras inference) with structured outputs
- **Market data**: Built-in GBM simulator (default) or Massive API (optional)

## Quick Start

```bash
# macOS / Linux
scripts/start_mac.sh            # builds the image on first run, opens http://localhost:8000
scripts/stop_mac.sh             # stops the container; data stays in the finally-data volume

# Windows (PowerShell)
.\scripts\start_windows.ps1
.\scripts\stop_windows.ps1
```

The start scripts create `.env` from `.env.example` if it is missing. Add your
`OPENROUTER_API_KEY` there (or set `LLM_MOCK=true`) and restart to enable chat; without it
the app works and chat answers with a fallback message. Pass `--build` / `-Build` to rebuild
the image after code changes.

Plain Docker equivalent:

```bash
docker build -t finally .
docker run -d --name finally -v finally-data:/app/db -p 127.0.0.1:8000:8000 --env-file .env finally
```

## Development

```bash
cd backend && uv run uvicorn app.main:app --reload --port 8000   # API on :8000, DB at db/finally.db
cd frontend && npm install && npm run dev                         # UI on :3000, proxies /api to :8000
```

## Testing

```bash
cd backend && uv run pytest              # backend unit + API tests
cd frontend && npm test                  # frontend unit tests (Vitest + Testing Library)

# End-to-end (Playwright, mock LLM, fresh DB on tmpfs)
cd test && npm run test:docker
```

## Environment Variables

| Variable             | Required | Description                                                          |
| -------------------- | -------- | -------------------------------------------------------------------- |
| `OPENROUTER_API_KEY` | For chat | OpenRouter API key for AI chat (the rest of the app works without it) |
| `MASSIVE_API_KEY`    | No       | Massive (Polygon.io) key for real market data; omit to use simulator |
| `MASSIVE_POLL_SECONDS` | No     | Massive snapshot poll interval in seconds (default 15)               |
| `LLM_MOCK`           | No       | Set `true` for deterministic mock LLM responses (testing)            |
| `DB_PATH`            | No       | SQLite file (default `db/finally.db`; `/app/db/finally.db` in Docker) |

## Project Structure

```
finally/
├── frontend/    # Next.js static export
├── backend/     # FastAPI uv project
├── planning/    # Project documentation and agent contracts
├── test/        # Playwright E2E tests
├── db/          # SQLite volume mount (runtime)
└── scripts/     # Start/stop helpers
```

## License

See [LICENSE](LICENSE).

## Documentation

- [`planning/PLAN.md`](planning/PLAN.md): the full specification and API contract
- [`planning/MARKET_DATA_SUMMARY.md`](planning/MARKET_DATA_SUMMARY.md): the market data layer
- [`docs/REVIEW.md`](docs/REVIEW.md): latest review of the plan
- [`docs/PROMPTS.md`](docs/PROMPTS.md): the prompts used to build the project
