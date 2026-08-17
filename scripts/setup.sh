#!/usr/bin/env bash
set -euo pipefail

# Colors
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

info()    { echo -e "${CYAN}[setup]${RESET} $*"; }
success() { echo -e "${GREEN}✓${RESET} $*"; }
warn()    { echo -e "${YELLOW}⚠${RESET} $*"; }
error()   { echo -e "${RED}✗${RESET} $*"; exit 1; }

echo -e "\n${BOLD}InboxOS Setup${RESET}\n"

# ── Python check ────────────────────────────────────────────────────────────
info "Checking Python version..."
if ! command -v python3 &>/dev/null; then
  error "python3 not found. Install Python 3.11+ from https://python.org"
fi
PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
if [[ "$PY_MAJOR" -lt 3 || ("$PY_MAJOR" -eq 3 && "$PY_MINOR" -lt 12) ]]; then
  error "Python 3.12+ required, found $PY_VERSION"
fi
success "Python $PY_VERSION"

# ── Node check ──────────────────────────────────────────────────────────────
info "Checking Node version..."
if ! command -v node &>/dev/null; then
  error "Node not found. Install Node 18+ from https://nodejs.org"
fi
NODE_VERSION=$(node --version | sed 's/v//')
NODE_MAJOR=$(echo "$NODE_VERSION" | cut -d. -f1)
if [[ "$NODE_MAJOR" -lt 18 ]]; then
  error "Node 18+ required, found $NODE_VERSION"
fi
success "Node $NODE_VERSION"

# ── Python venv ─────────────────────────────────────────────────────────────
info "Setting up Python virtual environment..."
if [[ ! -d "$ROOT/backend/.venv" ]]; then
  python3 -m venv "$ROOT/backend/.venv"
  success "Created backend/.venv"
else
  success "backend/.venv already exists"
fi

info "Installing Python dependencies..."
"$ROOT/backend/.venv/bin/pip" install --quiet --upgrade pip
"$ROOT/backend/.venv/bin/pip" install --quiet -e "$ROOT/backend[dev]"
success "Python dependencies installed"

# ── Node deps ───────────────────────────────────────────────────────────────
info "Installing Node dependencies..."
(cd "$ROOT/frontend" && npm install --silent)
success "Node dependencies installed"

# ── .env check ──────────────────────────────────────────────────────────────
if [[ ! -f "$ROOT/backend/.env" ]]; then
  warn "backend/.env not found."
  if [[ -f "$ROOT/backend/.env.example" ]]; then
    echo -e "  Run: ${CYAN}cp backend/.env.example backend/.env${RESET} and fill in your values."
  fi
  warn "The backend will not start without required environment variables."
else
  success "backend/.env found"
fi

echo -e "\n${GREEN}${BOLD}Setup complete!${RESET}"
echo -e "Run ${CYAN}npm run dev${RESET} to start both services.\n"
