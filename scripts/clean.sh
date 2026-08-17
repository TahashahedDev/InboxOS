#!/usr/bin/env bash
set -euo pipefail

GREEN='\033[0;32m'; CYAN='\033[0;36m'; RESET='\033[0m'

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo -e "${CYAN}[clean]${RESET} Removing build artifacts..."

rm -rf "$ROOT/frontend/.next"
echo -e "${GREEN}✓${RESET} frontend/.next"

find "$ROOT/backend" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
echo -e "${GREEN}✓${RESET} __pycache__ directories"

find "$ROOT/backend" -name "*.pyc" -delete 2>/dev/null || true
echo -e "${GREEN}✓${RESET} *.pyc files"

rm -rf "$ROOT/backend/.pytest_cache"
echo -e "${GREEN}✓${RESET} .pytest_cache"

rm -rf "$ROOT/backend/htmlcov"
echo -e "${GREEN}✓${RESET} htmlcov"

echo -e "\n${GREEN}Clean complete.${RESET}"
