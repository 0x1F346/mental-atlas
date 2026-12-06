#!/usr/bin/env bash
# Browser tests on a scratch stack: its own database (atlas_e2e), its own bucket and its
# own ports, with fake providers. The development stack and its data are not touched and
# can stay running. Pass Playwright arguments through, such as a spec file.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PG="localhost:${ATLAS_PG_PORT:-54329}"
API_PORT="${E2E_API_PORT:-8010}"
WEB_PORT="${E2E_WEB_PORT:-5183}"

export ATLAS_ENVIRONMENT=development
export ATLAS_PROVIDERS=fake
export ATLAS_DATABASE_URL="postgresql+psycopg://atlas_app:atlas_app@${PG}/atlas_e2e"
export ATLAS_DATABASE_OWNER_URL="postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas_e2e"
export ATLAS_S3_BUCKET=atlas-e2e
export ATLAS_WEB_ORIGIN="http://localhost:${WEB_PORT}"
export ATLAS_WORKER_NAME=worker-e2e
export ATLAS_SEED_USER_EMAIL=owner@example.com
export ATLAS_SEED_USER_PASSWORD=atlas-dev-scratch
export ATLAS_EMBEDDING_BASE_URL=
export ATLAS_EMBEDDING_MODEL=fake-embedding
export ATLAS_EMBEDDING_DIMENSION=256
export ATLAS_WEB_PORT="${WEB_PORT}"
export ATLAS_API_URL="http://localhost:${API_PORT}"
export E2E_BASE_URL="http://localhost:${WEB_PORT}"

cd "${ROOT}/backend"
# A fresh database each time, built from the migrations.
uv run python - <<PY
from sqlalchemy import create_engine, text
admin = create_engine("postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas", isolation_level="AUTOCOMMIT")
with admin.connect() as c:
    c.execute(text("DROP DATABASE IF EXISTS atlas_e2e WITH (FORCE)"))
    c.execute(text("CREATE DATABASE atlas_e2e OWNER atlas_owner"))
    c.execute(text("GRANT CONNECT ON DATABASE atlas_e2e TO atlas_app"))
scratch = create_engine("postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas_e2e", isolation_level="AUTOCOMMIT")
with scratch.connect() as c:
    c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
PY
uv run alembic upgrade head >/dev/null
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
pnpm exec vite >"${LOGS}/web.log" 2>&1 &
pids+=($!)

for _ in $(seq 1 60); do
  if curl -sf "http://localhost:${WEB_PORT}/api/v1/health" >/dev/null; then break; fi
  sleep 1
done
curl -sf "http://localhost:${WEB_PORT}/api/v1/health" >/dev/null || {
  echo "the scratch stack did not start; logs are in ${LOGS}" >&2
  exit 1
}

pnpm exec playwright test "$@"
