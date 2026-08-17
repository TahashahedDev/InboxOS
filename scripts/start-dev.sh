#!/usr/bin/env bash
set -euo pipefail

# Colors for prefixed log output
CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; RESET='\033[0m'

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PID_FILE="/tmp/inboxos-backend.pid"
FRONTEND_PID_FILE="/tmp/inboxos-frontend.pid"

warn() { echo -e "${YELLOW}[dev]${RESET} $*"; }
error() { echo -e "${RED}[dev]${RESET} $*"; }

# ── Port availability checks ─────────────────────────────────────────────────
port_in_use() { lsof -ti tcp:"$1" &>/dev/null 2>&1; }

if port_in_use 8000; then
  warn "Port 8000 is already in use. Backend may fail to start."
  warn "Run: kill \$(lsof -ti tcp:8000) to free it, or stop-dev.sh first."
fi

if port_in_use 3000; then
  warn "Port 3000 is already in use. Frontend may fail to start."
  warn "Run: kill \$(lsof -ti tcp:3000) to free it, or stop-dev.sh first."
fi

# ── venv check ───────────────────────────────────────────────────────────────
if [[ ! -f "$ROOT/backend/.venv/bin/uvicorn" ]]; then
  error "backend/.venv not found. Run: npm run setup"
  exit 1
fi

# ── Cleanup on Ctrl+C ────────────────────────────────────────────────────────
cleanup() {
  echo -e "\n${YELLOW}[dev]${RESET} Shutting down..."
  if [[ -f "$BACKEND_PID_FILE" ]]; then
    kill "$(cat "$BACKEND_PID_FILE")" 2>/dev/null || true
    rm -f "$BACKEND_PID_FILE"
  fi
  if [[ -f "$FRONTEND_PID_FILE" ]]; then
    kill "$(cat "$FRONTEND_PID_FILE")" 2>/dev/null || true
    rm -f "$FRONTEND_PID_FILE"
  fi
  # Kill any remaining processes on those ports
  lsof -ti tcp:8000 2>/dev/null | xargs kill 2>/dev/null || true
  lsof -ti tcp:3000 2>/dev/null | xargs kill 2>/dev/null || true
  echo -e "${YELLOW}[dev]${RESET} Stopped."
  exit 0
}
trap cleanup INT TERM

echo -e "${CYAN}[dev]${RESET} Starting InboxOS..."
echo -e "${CYAN}[dev]${RESET} Backend → http://localhost:8000 | Docs → http://localhost:8000/docs"
echo -e "${GREEN}[dev]${RESET} Frontend → http://localhost:3000"
echo -e "${YELLOW}[dev]${RESET} Press Ctrl+C to stop both services.\n"

# ── Start backend ─────────────────────────────────────────────────────────────
(
  cd "$ROOT/backend"
  .venv/bin/uvicorn app.main:app --reload --port 8000 2>&1 | \
    while IFS= read -r line; do echo -e "${CYAN}[backend]${RESET} $line"; done
) &
BACKEND_PID=$!
echo "$BACKEND_PID" > "$BACKEND_PID_FILE"

# ── Start frontend ────────────────────────────────────────────────────────────
(
  cd "$ROOT/frontend"
  npm run dev 2>&1 | \
    while IFS= read -r line; do echo -e "${GREEN}[frontend]${RESET} $line"; done
) &
FRONTEND_PID=$!
echo "$FRONTEND_PID" > "$FRONTEND_PID_FILE"

# Wait for either process to exit
wait "$BACKEND_PID" "$FRONTEND_PID"
cleanup
