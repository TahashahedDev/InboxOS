#!/usr/bin/env bash
set -euo pipefail

YELLOW='\033[1;33m'; GREEN='\033[0;32m'; RESET='\033[0m'

BACKEND_PID_FILE="/tmp/inboxos-backend.pid"
FRONTEND_PID_FILE="/tmp/inboxos-frontend.pid"

echo -e "${YELLOW}[dev]${RESET} Stopping InboxOS services..."

# Kill via PID files
if [[ -f "$BACKEND_PID_FILE" ]]; then
  kill "$(cat "$BACKEND_PID_FILE")" 2>/dev/null || true
  rm -f "$BACKEND_PID_FILE"
  echo -e "${YELLOW}[dev]${RESET} Backend stopped (pid file)"
fi

if [[ -f "$FRONTEND_PID_FILE" ]]; then
  kill "$(cat "$FRONTEND_PID_FILE")" 2>/dev/null || true
  rm -f "$FRONTEND_PID_FILE"
  echo -e "${YELLOW}[dev]${RESET} Frontend stopped (pid file)"
fi

# Also kill any remaining processes on the dev ports
if lsof -ti tcp:8000 &>/dev/null; then
  lsof -ti tcp:8000 | xargs kill 2>/dev/null || true
  echo -e "${YELLOW}[dev]${RESET} Killed remaining process on :8000"
fi

if lsof -ti tcp:3000 &>/dev/null; then
  lsof -ti tcp:3000 | xargs kill 2>/dev/null || true
  echo -e "${YELLOW}[dev]${RESET} Killed remaining process on :3000"
fi

echo -e "${GREEN}[dev]${RESET} Done."
