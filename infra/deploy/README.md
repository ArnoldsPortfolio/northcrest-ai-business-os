# Deploy shape

This branch does not deploy. Do not merge it, and do not point these files at a live database until Arnold says so.

## Budget path (default)

One cheap VPS (Hetzner or DigitalOcean) or a handful of Railway services, inside about $100–$300 a month.

- `docker compose up` brings Postgres, migrations, the API, the worker, the voice gateway, the desk, and one container per agent.
- Secrets stay in the host environment. `.env.example` lists the local names. The compose file only has obvious local passwords.
- Postgres in production is Neon, or Railway Postgres. The same Alembic history runs there. Later, AWS RDS or Aurora is the same URL shape.
- The API image command is `infra/docker/start-api.sh`: `alembic upgrade head`, then `python -m northcrest_db.seed`, then uvicorn on `0.0.0.0` and `PORT`. When `PORT` is unset the process uses 8000. Do not override the start command with `--port 8000`. Railway injects `PORT`, and a fixed port makes the healthcheck report service unavailable. The process does not listen until migrate and seed finish, so the healthcheck start delay has to cover that.

## Railway variables

Set these on the API service, per environment (staging and production are different values). Railway variables are the source. They do not go in git.

| Variable | What it is |
|---|---|
| `PORT` | Leave this to Railway. The process reads it. Do not pin 8000 in the start command. |
| `NORTHCREST_ENV` | `staging` or `production`. Anything other than `local` refuses to boot without `DATABASE_URL_PLATFORM`. |
| `SESSION_SECRET` | Staff session signing secret. Required outside local. |
| `DATABASE_URL` | `northcrest_app` connection. Pooled is fine for the API. |
| `DATABASE_URL_MIGRATE` | Direct owner connection. The start command runs `alembic upgrade head` and seed with it. |
| `DATABASE_URL_PLATFORM` | `northcrest_platform` connection. Required. There is no localhost fallback. |
| `DEMO_PASSWORD` | Used only when seed creates the fictional tenant staff. Set it per environment so the in-code local default is not the one that runs. |
| `PLATFORM_ADMIN_PASSWORD` | Password for the seeded platform admin `admin@test.com`. Required when seed creates that account. Set it per environment. Do not commit a value. Staging updates that row in the database separately. |
| `SEED_DEMO_DATA` | Leave unset on real deployments. Only `1` creates the fictional demo companies and people. |
| `PURGE_DEMO_ON_START` | Set to `1` for one deploy to remove demo companies already in the database (needs `COMPANY_NAME`, `OWNER_EMAIL`, `OWNER_PASSWORD` set first; take a backup). Unset it afterwards. |
| `COMPANY_NAME`, `OWNER_EMAIL`, `OWNER_PASSWORD` | When all three are set, start creates your real company and its first owner (once). Optional: `OWNER_FULL_NAME`, `COMPANY_TIMEZONE`. The owner sees first-run setup on first sign-in. Keep `OWNER_PASSWORD` in Railway only. |
| `APPLICATION_ALERT_EMAIL` | Your address. When email is set up, this address gets a message each time someone submits the get-started form or desk feedback. Leave empty for no alerts. |
| `ENABLE_API_DOCS` | Leave unset or `false`. Docs stay off on staging and production even if this is true, because `NORTHCREST_ENV` is not local. |

### Removing the demo companies from an existing database

A database that was started with demo data still holds Summit Peak and Red Mesa (and demo records in North Crest). Nothing deletes them on deploy. Set `COMPANY_NAME`, `OWNER_EMAIL` and `OWNER_PASSWORD`, redeploy, and confirm you can sign in as that owner. Then, from a Railway shell on the API service:

```bash
python -m northcrest_db.purge_demo          # lists what would be removed
python -m northcrest_db.purge_demo --yes    # removes it
```

It refuses to run when no real owner exists. The platform admin and the built-in workflows stay. This cannot be undone, so take a database backup first.

The worker service, if it is separate, also needs `DATABASE_URL_WORKER` for `northcrest_worker`. It must keep its own start command (`python -m northcrest_worker.main`). It does not use `start-api.sh`.

`DATABASE_URL_PLATFORM` must be set per environment through Railway variables. The role password is rotated with `ALTER ROLE northcrest_platform` outside of git. Put the new password only in that variable.

Staging is already at migration `0011_workflow_modules`, and `northcrest_platform` already exists there. That revision is not run again. `0012_workflow_specs` adds the spec version table and does not change the platform role password. A database that applies `0011` for the first time creates the role with no password unless `NORTHCREST_PLATFORM_DB_PASSWORD` is set on that migration run. After the role exists, rotate the password with `ALTER ROLE`, then set `DATABASE_URL_PLATFORM`. Do not commit `NORTHCREST_PLATFORM_DB_PASSWORD`.

Local docker and CI pass role passwords through `NORTHCREST_APP_DB_PASSWORD`, `NORTHCREST_WORKER_DB_PASSWORD`, and `NORTHCREST_PLATFORM_DB_PASSWORD`. The local defaults live in `docker-compose.yml` and `.env.example`. `infra/docker/init-roles.sql` only receives them as psql variables.

## AWS later

Set `HOSTING_TARGET=aws` and replace `HttpAgentRuntime` URLs with the ECS, EC2, or Firecracker endpoints. The agent command stays `python -m northcrest_agents.serve`. The desk and the flows do not change.

## Health checks

Not a deploy. When a host is configured later, use these paths:

- API on Railway: `GET /health`
- Desk: `GET /api/health` (no session)

Both return `{"ok": true, "version": "..."}`. They do not describe the host or the database. The desk proxy allowlist also forwards `GET /api/backend/health` to the API `GET /health`.

## Deferred: Railway alerting

Railway monitors and alerts require the Pro plan. The workspace is on Hobby. The upgrade is deferred pending Arnold's approval. Until then, the interim options are Railway deploy-failure email notifications and a free external uptime monitor on `/api/health`.

`/api/health` does not read the session. `GET /api/backend/health` is the same API payload, forwarded by the desk proxy allowlist.

## What is intentionally absent

No live account ids, no production passwords, no `terraform apply`, no Railway or Vercel deploy from this branch.
