#!/usr/bin/env bash
# The whole app over an invented life, to look at and play with: its own database
# (atlas_demo), its own bucket and its own ports, with fake providers and no outside call.
# The development stack and its data are not touched and can stay running.
#
#   make demo            start it; what you changed last time is still there
#   make demo FRESH=1    throw the demo's database away and begin again
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PG="localhost:${ATLAS_PG_PORT:-54329}"
API_PORT="${DEMO_API_PORT:-8011}"
WEB_PORT="${DEMO_WEB_PORT:-5193}"

export ATLAS_ENVIRONMENT=development
export ATLAS_PROVIDERS=fake
export ATLAS_DATABASE_URL="postgresql+psycopg://atlas_app:atlas_app@${PG}/atlas_demo"
export ATLAS_DATABASE_OWNER_URL="postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas_demo"
export ATLAS_S3_BUCKET=atlas-demo
# By number, not by name: a browser keeps one sign-in for all of localhost, and this one
# must not push the development stack's out.
export ATLAS_WEB_ORIGIN="http://127.0.0.1:${WEB_PORT}"
export ATLAS_WORKER_NAME=worker-demo
export ATLAS_SEED_USER_EMAIL=owner@example.com
export ATLAS_SEED_USER_PASSWORD=an-invented-life
export ATLAS_EMBEDDING_BASE_URL=
export ATLAS_EMBEDDING_MODEL=fake-embedding
export ATLAS_EMBEDDING_DIMENSION=256
export ATLAS_WEB_PORT="${WEB_PORT}"
export ATLAS_API_URL="http://127.0.0.1:${API_PORT}"

cd "${ROOT}/backend"
uv run python - "${FRESH:-}" <<PY
import sys
from sqlalchemy import create_engine, text
owner = "postgresql+psycopg://atlas_owner:atlas_owner@${PG}"
with create_engine(f"{owner}/atlas", isolation_level="AUTOCOMMIT").connect() as c:
    if sys.argv[1]:
        c.execute(text("DROP DATABASE IF EXISTS atlas_demo WITH (FORCE)"))
    if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'atlas_demo'")):
        c.execute(text("CREATE DATABASE atlas_demo OWNER atlas_owner"))
        c.execute(text("GRANT CONNECT ON DATABASE atlas_demo TO atlas_app"))
with create_engine(f"{owner}/atlas_demo", isolation_level="AUTOCOMMIT").connect() as c:
    c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
PY
uv run alembic upgrade head >/dev/null 2>&1
uv run python -m atlas.cli set-password >/dev/null

LOGS="$(mktemp -d)"
pids=()
stop() {
  for pid in "${pids[@]}"; do kill "${pid}" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap stop EXIT

uv run uvicorn atlas.api.app:app --port "${API_PORT}" >"${LOGS}/api.log" 2>&1 &
pids+=($!)
uv run python -m atlas.worker >"${LOGS}/worker.log" 2>&1 &
pids+=($!)
cd "${ROOT}/web"
pnpm exec vite --host 127.0.0.1 >"${LOGS}/web.log" 2>&1 &
pids+=($!)

for _ in $(seq 1 60); do
  if curl -sf "${ATLAS_WEB_ORIGIN}/api/v1/health" >/dev/null; then break; fi
  sleep 1
done
curl -sf "${ATLAS_WEB_ORIGIN}/api/v1/health" >/dev/null || {
  echo "the demo did not start; logs are in ${LOGS}" >&2
  exit 1
}

cd "${ROOT}/backend"
uv run python "${ROOT}/scripts/demo_seed.py" "${ATLAS_WEB_ORIGIN}" "${ROOT}/evals/fixtures/synthetic/life_story.json"
cat <<TXT

  The demo is at ${ATLAS_WEB_ORIGIN}/atlas
  Email     ${ATLAS_SEED_USER_EMAIL}
  Password  ${ATLAS_SEED_USER_PASSWORD}

  Everything in it is invented. Stop it with Ctrl+C.

TXT
wait
