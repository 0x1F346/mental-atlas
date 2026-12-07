#!/usr/bin/env bash
# Runs a scorecard (the extraction one unless EVAL_SCRIPT names another) on the scratch database `atlas_scratch` and the bucket
# `atlas-scratch`, never on the development database (D-087, D-090). The database is
# made on first use and brought up to the latest migration every time. Arguments go to
# evals/run_eval.py.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PG="localhost:${ATLAS_PG_PORT:-54329}"

export ATLAS_DATABASE_URL="postgresql+psycopg://atlas_app:atlas_app@${PG}/atlas_scratch"
export ATLAS_DATABASE_OWNER_URL="postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas_scratch"
export ATLAS_S3_BUCKET=atlas-scratch
export ATLAS_WORKER_NAME=worker-scratch

cd "${ROOT}/backend"
uv run python - <<PY
from sqlalchemy import create_engine, text
admin = create_engine("postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas", isolation_level="AUTOCOMMIT")
with admin.connect() as c:
    if not c.execute(text("SELECT 1 FROM pg_database WHERE datname = 'atlas_scratch'")).first():
        c.execute(text("CREATE DATABASE atlas_scratch OWNER atlas_owner"))
        c.execute(text("GRANT CONNECT ON DATABASE atlas_scratch TO atlas_app"))
scratch = create_engine("postgresql+psycopg://atlas_owner:atlas_owner@${PG}/atlas_scratch", isolation_level="AUTOCOMMIT")
with scratch.connect() as c:
    c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
PY
uv run alembic upgrade head >/dev/null
uv run python -m atlas.cli ensure-bucket >/dev/null
exec uv run python "../evals/${EVAL_SCRIPT:-run_eval.py}" "$@"
