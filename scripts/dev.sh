#!/usr/bin/env bash
# Starts solver (8001), gateway (8080) and web (5173).
#   scripts/dev.sh           start everything; Ctrl+C stops it
#   scripts/dev.sh --smoke   start, probe web -> gateway -> solver, print the result, stop (exit 0/1)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example (no secrets in it)."
fi
set -a
# shellcheck disable=SC1091
. ./.env
set +a

GATEWAY_PORT="${GATEWAY_PORT:-8080}"
SOLVER_PORT="${SOLVER_PORT:-8001}"
WEB_PORT=5173
READY_TIMEOUT_SECONDS=90
SMOKE=0
[ "${1:-}" = "--smoke" ] && SMOKE=1

echo "Installing dependencies if needed..."
uv sync --all-packages --quiet
[ -d web/node_modules ] || (cd web && npm install --no-audit --no-fund)
(cd gateway && go build -o bin/gateway ./cmd/gateway)

mkdir -p .run
PIDS=()
stop_all() { for pid in "${PIDS[@]:-}"; do [ -n "$pid" ] && kill "$pid" 2>/dev/null || true; done; }
trap stop_all EXIT INT TERM

start() { # name, directory, command...
  local name="$1" dir="$2"; shift 2
  if [ "$SMOKE" = 1 ]; then
    (cd "$dir" && exec "$@" >"$ROOT/.run/$name.out.log" 2>"$ROOT/.run/$name.err.log") &
  else
    (cd "$dir" && exec "$@") &
  fi
  PIDS+=("$!")
  echo "started $name"
}

start solver "$ROOT" uv run --package sutra-solver uvicorn sutra_solver.app:app --host 127.0.0.1 --port "$SOLVER_PORT"
start gateway "$ROOT/gateway" ./bin/gateway
start web "$ROOT/web" npm run dev

DEADLINE=$((SECONDS + READY_TIMEOUT_SECONDS))
RESPONSE=""
until RESPONSE="$(curl -fsS --max-time 3 "http://127.0.0.1:$WEB_PORT/api/hello" 2>/dev/null)"; do
  [ "$SECONDS" -ge "$DEADLINE" ] && { RESPONSE=""; break; }
  sleep 0.7
done

if [ "$SMOKE" = 1 ]; then
  if [ -n "$RESPONSE" ] && echo "$RESPONSE" | grep -q '"service":"solver"'; then
    echo "GATE PASS: web -> gateway -> solver"
    echo "$RESPONSE"
    exit 0
  fi
  echo "GATE FAIL: no healthy chain within ${READY_TIMEOUT_SECONDS}s. See .run/*.log" >&2
  exit 1
fi

echo "web http://127.0.0.1:$WEB_PORT   gateway http://127.0.0.1:$GATEWAY_PORT   solver http://127.0.0.1:$SOLVER_PORT"
echo "Ctrl+C to stop."
wait
