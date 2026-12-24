#!/bin/sh
# Backup restore drill. Dumps the database, restores it into a scratch database, and checks that every table has the same row count.
# Usage: DATABASE_URL_MIGRATE=postgresql://user:pass@host:5432/northcrest sh scripts/restore_drill.sh
# Analogy: a fire drill for your data. You find out the backup works before the day you need it.
set -eu
SRC="${DATABASE_URL_MIGRATE:?Set DATABASE_URL_MIGRATE to an admin connection for the database to back up}"
BASE="${SRC%/*}"
SCRATCH="northcrest_restore_drill"
DUMP="$(mktemp -t northcrest_drill.XXXXXX)"
trap 'rm -f "$DUMP"; psql "$BASE/postgres" -qc "DROP DATABASE IF EXISTS $SCRATCH" >/dev/null 2>&1 || true' EXIT

echo "1/4 Dumping the database"
pg_dump --format=custom --no-owner --file "$DUMP" "$SRC"
echo "2/4 Restoring into a scratch database"
psql "$BASE/postgres" -qc "DROP DATABASE IF EXISTS $SCRATCH" -c "CREATE DATABASE $SCRATCH"
psql "$BASE/$SCRATCH" -qc "CREATE EXTENSION IF NOT EXISTS vector" >/dev/null 2>&1 || true
pg_restore --no-owner --dbname "$BASE/$SCRATCH" "$DUMP" >/dev/null 2>&1 || true
echo "3/4 Comparing row counts for every table"
COUNT_SQL="SELECT relname || '=' || n_live_tup FROM pg_stat_user_tables ORDER BY relname"
counts() {
  psql "$1" -qAt -c "ANALYZE" -c "SELECT quote_ident(tablename) FROM pg_tables WHERE schemaname='public' ORDER BY tablename" | while read -r table; do
    [ -n "$table" ] && echo "$table=$(psql "$1" -qAt -c "SELECT count(*) FROM public.$table")"
  done
}
counts "$SRC" > "$DUMP.src"
counts "$BASE/$SCRATCH" > "$DUMP.dst"
if diff -q "$DUMP.src" "$DUMP.dst" >/dev/null; then
  echo "4/4 PASS: $(wc -l < "$DUMP.src") tables, every row count matches"
  rm -f "$DUMP.src" "$DUMP.dst"
else
  echo "4/4 FAIL: these tables differ"
  diff "$DUMP.src" "$DUMP.dst" || true
  rm -f "$DUMP.src" "$DUMP.dst"
  exit 1
fi
