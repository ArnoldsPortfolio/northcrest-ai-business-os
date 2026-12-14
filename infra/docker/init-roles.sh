#!/bin/sh
# Local and CI login roles. Passwords come from the environment, never from this file.
set -eu

: "${NORTHCREST_APP_DB_PASSWORD:?NORTHCREST_APP_DB_PASSWORD is required}"
: "${NORTHCREST_WORKER_DB_PASSWORD:?NORTHCREST_WORKER_DB_PASSWORD is required}"

platform_password="${NORTHCREST_PLATFORM_DB_PASSWORD:-}"
if [ -n "$platform_password" ]; then
  set_platform_password=1
else
  set_platform_password=0
fi

script_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ -n "${NORTHCREST_INIT_ROLES_SQL:-}" ]; then
  sql_file="$NORTHCREST_INIT_ROLES_SQL"
else
  sql_file="$script_dir/init-roles.sql"
fi

run_psql() {
  if [ -n "${DATABASE_URL_MIGRATE:-}" ]; then
    psql "$DATABASE_URL_MIGRATE" "$@"
    return
  fi
  psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" "$@"
}

run_psql \
  -v ON_ERROR_STOP=1 \
  -v "app_password=${NORTHCREST_APP_DB_PASSWORD}" \
  -v "worker_password=${NORTHCREST_WORKER_DB_PASSWORD}" \
  -v "platform_password=${platform_password}" \
  -v "set_platform_password=${set_platform_password}" \
  -f "$sql_file"
