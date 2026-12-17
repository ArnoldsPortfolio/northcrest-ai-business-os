#!/bin/sh
# API process start. Migrations and first-run setup run first (demo data only when SEED_DEMO_DATA=1). Railway sets PORT.
set -eu
host="$(python -c 'from northcrest_api.serve import bind_host; print(bind_host())')"
port="$(python -c 'from northcrest_api.serve import bind_port; print(bind_port())')"
alembic upgrade head && python -m northcrest_db.seed && exec python -m uvicorn northcrest_api.main:app --host "$host" --port "$port"
