# Deploy shape (not deployed)

Nothing in this repository has been deployed. Do not point these files at a live Neon project or a VPS until Arnold says so.

## Budget path (default)

One cheap VPS (Hetzner or DigitalOcean) or a handful of Railway services, inside about $100–$300 a month.

- `docker compose up` brings Postgres, migrations, the API, the worker, the voice gateway, the desk, and one container per agent.
- Secrets stay in the host environment. `.env.example` lists the names. The compose file only has obvious local passwords.
- Postgres in production is Neon. The same Alembic history runs there. Later, AWS RDS or Aurora is the same URL shape.

## AWS later

Set `HOSTING_TARGET=aws` and replace `HttpAgentRuntime` URLs with the ECS, EC2, or Firecracker endpoints. The agent command stays `python -m northcrest_agents.serve`. The desk and the flows do not change.

## Health checks

Not a deploy. When a host is configured later, use these paths:

- API on Railway: `GET /health`
- Desk: `GET /api/health` (no session)

Both return `{"ok": true, "version": "..."}`. They do not describe the host or the database.

## What is intentionally absent

No live account ids, no production passwords, no `terraform apply`, no Railway or Vercel deploy from this branch.
