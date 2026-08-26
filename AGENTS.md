# Wise Analytics — Agent Instructions

## Quick Start

```sh
wails dev       # Live development (hot-reload frontend + Go backend)
wails build     # Production build → build/bin/WiseAnalytics
cd frontend && npm run dev   # Standalone frontend dev server
cd frontend && npm run lint  # Lint frontend
```

## Project Overview

Wise Analytics is a **Wails v2** desktop trading terminal. The frontend is **React + TypeScript + Tailwind CSS + shadcn/ui**, the backend is **Go** with SQLite. A separate **FastAPI** server (port 8000) provides external auth and market data — the desktop app consumes it via HTTP.

| Layer | Tech | Key Files |
|---|---|---|
| Entry | Wails v2 | `main.go`, `wails.json` |
| Go Backend | Go + SQLite | `backend/internal/` |
| React Frontend | Vite + React + Tailwind | `frontend/src/` |
| External API | FastAPI (Python) | `BACKEND_README.md` for docs |

## Architecture — Desktop Mode vs Web Mode

The frontend detects the runtime at `src/lib/platform.ts`:

- **Desktop mode** (`window.go?.main?.App` exists): Communicates with Go via the **Wails JavaScript bridge** — calls Go methods directly. No HTTP needed for Wails-bound operations.
- **Web mode** (fallback): Calls go through `apiClient()` in `src/api/client.ts` targeting the external FastAPI server.

API functions in `src/api/` use a dual-path pattern:

```typescript
export const getInstruments = async () => {
  if (isDesktop()) return await wailsGetInstruments();
  return apiClient(`${API_V2_BASE_URL}/market-data/instruments/`, ...);
};
```

**Add new Wails-bound Go methods** in `app.go` on the `App` struct — Wails auto-binds all exported methods at build time. Re-run `wails dev` to regenerate the JS bridge.

## Backend Conventions

### Structure
```
backend/
├── cmd/desktop/main.go     # CLI test runner
├── cmd/server/main.go       # HTTP server (stub)
├── internal/
│   ├── config/              # JSON config + env loader
│   ├── database/            # SQLite connection + migrations
│   ├── lib/                 # HTTP client, broker token resolution, utils
│   ├── models/              # Domain types (`db.go`, `historical.go`) + API path constants (`endpoints.go`)
│   ├── repository/          # DB access — one file per entity
│   ├── service/             # Business logic — one file per domain
│   └── validation/          # Custom go-playground/validator rules
└── pkg/app/app.go           # DesktopApp composition root
```

### Key Rules

1. **No DI framework** — use manual constructor injection: `NewXxxRepo(db)`, `NewXxxService(repo, log)`
2. **DesktopApp** (`pkg/app/app.go`) is the **composition root** — all services are created in `InitDesktop()`
3. **`app.go` (root)** — all Wails-exposed methods must go here, delegate to `DesktopApp`
4. **Config** from JSON files in `backend/internal/config/config.{environment}.json` (or env vars via `config.LoadConfig()`)
5. **Secrets** in OS keychain via `go-keyring`, service name `"wise-analytics"`, key format `{userID}/{brokerName}/{api-key|access-token}`
6. **API path constants** in `models/endpoints.go` — never hardcode URLs
7. **Helpers shared across services** go in `lib/` — e.g., `lib.ResolveBrokerToken()`, `lib.MapExchange()`
8. **Business logic** goes in `service/` — one file per domain (`broker_service.go`, `historical_service.go`, `holding_service.go`, etc.)
9. **Request/Response structs** go in `models/` — e.g., `models.HistoricalDataRequest`, `models.HistoricalDataResult`, `models.BrokerHolding`

### Data Flow (Example: Historical Data)
```
Frontend → wailsGetHistoricalData() → app.go (App.GetHistoricalDataForSymbol)
  → DesktopApp.GetHistoricalDataForSymbol()
    → HistoricalService.GetHistoricalData()
      1. keyring.Get() for API key + access token
      2. lib.ResolveBrokerToken() → external API
      3. broker.GetHistoricalData() → marketconnector SDK
      4. Return candles
```

## Frontend Conventions

### Structure
```
src/
├── api/           # API modules — one file per domain (auth, market, watchlist, brokerWails, etc.)
├── components/    # Shared components + ui/ (shadcn/ui)
├── contexts/      # React Context providers (Auth, Broker, Preferences)
├── hooks/         # Custom hooks
├── lib/           # Utilities (platform.ts, utils.ts)
└── pages/         # Page components (~18 pages)
```

### Key Rules

1. **Auth tokens** stored in `localStorage` key `"authUser"`, injected by `client.ts` automatically
2. **Broker sessions** managed by `BrokerContext` — polls every 10s to validate, shows brokers immediately before validation completes
3. **API functions** in `src/api/` must check `isDesktop()` if a Wails binding exists, otherwise use `apiClient()`
4. **shadcn/ui components** in `src/components/ui/`, import as `@/components/ui/button`
5. **CSS** uses Tailwind utility classes + CSS variables for theming (`hsl(var(--primary))`)
6. **Routes** in `src/App.tsx` — all protected routes use `<ProtectedRoute>` wrapper
7. **Channel-based UI** pattern for real-time data (`recharts` + WebSocket in Market.tsx)

## Database

**SQLite** via `modernc.org/sqlite` (pure Go, no CGO). Migrations run on every startup using `IF NOT EXISTS` (idempotent). Embedding via `//go:embed sqlite/*.sql`.

| Table | Purpose |
|---|---|
| `users_local` | Cached user credentials/tokens |
| `master_token_list` | Market instruments cache |
| `broker_token_list` | Broker-specific token mappings |
| `broker_info` | Non-sensitive broker metadata |
| `_sync_tracker` | Single-row instrument sync tracker |

## External API (FastAPI)

The app depends on a FastAPI server at `http://127.0.0.1:8000` (dev) or `https://api.wiseanalytics.in` (prod). Full endpoint docs in `BACKEND_README.md`. Key endpoints:

- `POST /api/v1/auth/login` — OAuth2 password grant
- `GET /api/v2/market-data/instruments/` — Full instrument list
- `POST /api/v2/market-data/broker-tokens/` — Resolve broker tokens
- `GET /users/watchlists/` — User watchlists
- `POST /market-connector/historical-data` — Historical data (web mode only)

## Common Pitfalls

1. **Keyring key mismatch** — always pass the **auth user ID** (from `user.user_id`) and **lowercase broker name** (e.g. `"angelone"`) when calling Wails broker methods. Never pass the broker client code as user ID.
2. **Wails bindings** — after adding methods to `app.go`, re-run `wails dev` to regenerate the JS bridge. `frontend/wailsjs/go/main/App.js` is auto-generated, do not edit manually.
3. **`go-keyring` on headless Linux** — may need `secret-tool` or `gnome-keyring` installed. Falls back to error if keyring unavailable.
4. **SQLite concurrency** — `MaxOpenConns: 1`. Long-running transactions block all other DB access.
5. **Migration idempotency** — always use `IF NOT EXISTS` / `CREATE TABLE IF NOT EXISTS` in migration SQL.
6. **Config loading** — `config.LoadConfig()` reads env vars (works server-side). `loadDesktopConfig()` reads JSON files (works for Wails binary). Choose the right loader.
