#!/bin/sh
# API process start. Migrations and first-run setup run first (demo data only when SEED_DEMO_DATA=1). Railway sets PORT.
# PURGE_DEMO_ON_START=1 removes the fictional demo companies once a real owner exists; it refuses otherwise. Unset it after one deploy.
set -eu
host="$(python -c 'from northcrest_api.serve import bind_host; print(bind_host())')"
port="$(python -c 'from northcrest_api.serve import bind_port; print(bind_port())')"
alembic upgrade head
python -m northcrest_db.seed
if [ "${PURGE_DEMO_ON_START:-}" = "1" ]; then
  python -m northcrest_db.purge_demo --yes || echo "Demo data was not removed (see the message above). The app is starting anyway."
fi
exec python -m uvicorn northcrest_api.main:app --host "$host" --port "$port"
