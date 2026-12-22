# Agentic Trading — Web App (sub-project 9)

A web UI that runs the real, deterministic engine (`src/barstore/`) on a **synthetic
demo dataset** so the whole pipeline is visible and clickable — decoupled from the
pending EODHD / vendor-data decision.

- **backend/** — FastAPI app, a thin JSON adapter over the engine (`service.py`),
  plus the synthetic dataset generator (`demo_data.py`).
- **frontend/** — React + Vite + TypeScript + Tailwind, five pages
  (Today, Backtest, Scorecard, Paper, Strategies). Charts via Recharts.

## Run it locally

From the repo root:

```bash
# 1. seed the synthetic store into ./data (run once)
.venv/bin/python scripts/seed_demo.py

# 2. backend on :8000
BARSTORE_DATA_DIR=./data .venv/bin/uvicorn app:app --app-dir webapp/backend --port 8000

# 3. frontend dev server on :5173 (proxies /api -> :8000)
cd webapp/frontend && npm install && npm run dev
```

Then open http://localhost:5173.

## Tests

```bash
.venv/bin/python -m pytest              # engine + backend (service & API via TestClient)
cd webapp/frontend && npm run build     # typecheck + production build
```

## Swapping in real data

The app reads a normal `BarStore`. Point `BARSTORE_DATA_DIR` at a store built from a
real ingest and every page shows real output — no code changes.

## Running as a service (this machine)

`deploy/com.agentictrading.web.plist` (copy to ~/Library/LaunchAgents, `launchctl load`) keeps
the app up on **http://localhost:8001** — `scripts/run_web.sh` builds the frontend and the
backend serves it (port 8000 belongs to another app). `com.agentictrading.livestream` starts
the Live stream weekdays 6:20 AM PT and `com.agentictrading.livestream-stop` stops it at
1:10 PM PT (`scripts/live_stream.py start|stop`). For frontend development, run
`API_TARGET=http://127.0.0.1:8001 npx vite --port 5174`.
