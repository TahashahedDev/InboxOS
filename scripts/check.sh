#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'; RED='\033[0;31m'; CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PASS=0; FAIL=0

run_check() {
  local name="$1"; shift
  echo -e "\n${CYAN}[check]${RESET} Running: $name"
  if "$@"; then
    echo -e "${GREEN}✓${RESET} $name passed"
    PASS=$((PASS + 1))
  else
    echo -e "${RED}✗${RESET} $name failed"
    FAIL=$((FAIL + 1))
  fi
}

echo -e "\n${BOLD}InboxOS Quality Checks${RESET}\n"

# Ruff (Python linter)
run_check "Ruff (Python lint)" \
  "$ROOT/backend/.venv/bin/python" -m ruff check "$ROOT/backend/app/"

# Ruff (Python format check)
run_check "Ruff (Python format)" \
  "$ROOT/backend/.venv/bin/python" -m ruff format --check "$ROOT/backend/app/"

# Pytest
run_check "Pytest (backend tests)" \
  "$ROOT/backend/.venv/bin/python" -m pytest "$ROOT/backend" -q --tb=short

# TypeScript
run_check "TypeScript (type-check)" \
  bash -c "cd '$ROOT/frontend' && npm run type-check"

# ESLint
run_check "ESLint (frontend lint)" \
  bash -c "cd '$ROOT/frontend' && npm run lint"

# Summary
echo -e "\n${BOLD}Results:${RESET} ${GREEN}$PASS passed${RESET}, ${RED}$FAIL failed${RESET}"
[[ "$FAIL" -eq 0 ]]
