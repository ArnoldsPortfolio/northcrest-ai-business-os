# Local test environment

Analogy: a test kitchen. Start from a clean counter every time, or yesterday's mess will make today's dish fail.

## One-time per session
```bash
pg_ctlcluster 16 main start        # Postgres 16 with pgvector
```
The tests read these variables (CI uses the same values; see `.github/workflows/test.yml`): `DATABASE_URL`, `DATABASE_URL_MIGRATE`, `DATABASE_URL_WORKER`, `DATABASE_URL_PLATFORM`, `NORTHCREST_APP_DB_PASSWORD`, `NORTHCREST_WORKER_DB_PASSWORD`, `NORTHCREST_PLATFORM_DB_PASSWORD`, `DEMO_PASSWORD`, `PLATFORM_ADMIN_PASSWORD`, `NORTHCREST_ENV=local`, `SESSION_SECRET`, `SEED_DEMO_DATA=1` (for the seed step). Keep them in a file outside the repo and export them in the **same command** as psql or pytest (the shell forgets between commands).

## Fresh database (do this for a full run)
```bash
psql "<postgres admin url>/postgres" -c "DROP DATABASE IF EXISTS northcrest WITH (FORCE)" -c "CREATE DATABASE northcrest"
psql "$DATABASE_URL_MIGRATE" -c "CREATE EXTENSION vector"
sh infra/docker/init-roles.sh
python -m northcrest_db.migrate
SEED_DEMO_DATA=1 python -m northcrest_db.seed
timeout 590 python -m pytest -q
```
Expect the full run to take about two minutes.

## Rules
- **Never run two pytest runs at once** on one database.
- **Stale state causes false failures.** Some tests leave settings behind (for example the receptionist engine left on `cascade`). When a test that has nothing to do with your change fails, rebuild the database and run again before debugging.
- Tests clean up their own rows. When you write one, delete what it created at the start and the end (see `tests/test_lead_texts.py`) and use phone numbers like `303555019x` so it is easy to find.
- Run one file while developing (`pytest -q tests/test_x.py`), the whole suite once before the PR.
- Stop Postgres when you are done (`pg_ctlcluster 16 main stop`).
