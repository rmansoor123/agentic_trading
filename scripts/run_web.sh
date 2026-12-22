#!/bin/bash
# The web app as a service (launchd com.agentictrading.web, kept alive): builds the frontend,
# then serves pages + API on http://localhost:8001 (port 8000 belongs to another app).
cd /Users/ranakhan/ClaudeCodeTest/Agentic_Trading || exit 1
set -a; source .env; set +a
export BARSTORE_DATA_DIR="$(pwd)/data"
echo "=== $(date) web start ==="
(cd webapp/frontend && npm run build >/dev/null 2>&1) || echo "WARNING: frontend build failed (serving the previous build)"
exec .venv/bin/uvicorn app:app --app-dir webapp/backend --host 127.0.0.1 --port "${WEB_PORT:-8001}"
