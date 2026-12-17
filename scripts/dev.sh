#!/usr/bin/env bash
# One-command local run against Postgres. Docker Compose is the full multi-container path.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export NORTHCREST_ENV=local
export SESSION_SECRET="${SESSION_SECRET:-local-dev-only-change-me}"
export DEMO_PASSWORD="${DEMO_PASSWORD:-summit-peak-demo}"
export SEED_DEMO_DATA="${SEED_DEMO_DATA:-1}"
export DATABASE_URL="${DATABASE_URL:-postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest}"
export DATABASE_URL_MIGRATE="${DATABASE_URL_MIGRATE:-postgresql://postgres:postgres@localhost:5432/northcrest}"
export DATABASE_URL_WORKER="${DATABASE_URL_WORKER:-postgresql://northcrest_worker:northcrest_worker@localhost:5432/northcrest}"
export DATABASE_URL_PLATFORM="${DATABASE_URL_PLATFORM:-postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest}"
export HOSTING_TARGET="${HOSTING_TARGET:-budget_vm}"
export API_URL="${API_URL:-http://127.0.0.1:8000}"
python3 -m northcrest_db.migrate
python3 -m northcrest_db.seed
python3 -m uvicorn northcrest_api.main:app --host 0.0.0.0 --port "${API_PORT:-8000}" &
API_PID=$!
trap 'kill $API_PID' EXIT
cd apps/admin-web
npm run dev
