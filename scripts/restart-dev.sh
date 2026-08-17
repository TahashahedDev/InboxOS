#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"$ROOT/stop-dev.sh"
sleep 1
exec "$ROOT/start-dev.sh"
