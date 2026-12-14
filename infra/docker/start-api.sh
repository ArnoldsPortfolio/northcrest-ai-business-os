#!/bin/sh
# API process start. Migrations and seed run first. Railway sets PORT.
set -eu
host="$(python -c 'from northcrest_api.serve import bind_host; print(bind_host())')"
port="$(python -c 'from northcrest_api.serve import bind_port; print(bind_port())')"
alembic upgrade head && python -m northcrest_db.seed && exec python -m uvicorn northcrest_api.main:app --host "$host" --port "$port"
