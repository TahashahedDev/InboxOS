#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'; RED='\033[0;31m'; CYAN='\033[0;36m'; RESET='\033[0m'

URL="${INBOXOS_API_URL:-http://localhost:8000}"

echo -e "${CYAN}[health]${RESET} Checking $URL/health ..."

if response=$(curl -sf --max-time 5 "$URL/health" 2>/dev/null); then
  echo -e "${GREEN}✓${RESET} Backend healthy: $response"
  exit 0
else
  echo -e "${RED}✗${RESET} Backend not reachable at $URL"
  echo "  Is the server running? Try: npm run dev"
  exit 1
fi
