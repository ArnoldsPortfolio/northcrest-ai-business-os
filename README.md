# North Crest AI Business OS

Multi-tenant desk for home-services companies. Agents run the journey. Postgres is the system of record.

Nothing here is deployed.

## Run locally

Postgres, the API, the worker, the voice gateway, the desk, and one container per agent:

```bash
docker compose up --build
```

Open http://localhost:3000 and sign in as `jordan.hale@summitpeak.example` / `summit-peak-demo`. That password is local demo data only.

If you already have Postgres on the host with the roles in `.env.example`:

```bash
pip install -e '.[dev]'
./scripts/dev.sh
```

`scripts/dev.sh` migrates, seeds, and starts the API and the Next.js desk. The agent containers are the compose path.

To try the desk with seeded fictional data and no API or database:

```bash
cd apps/admin-web && npm install && NEXT_PUBLIC_DESK_ADAPTER=mock npm run dev
```

## Checks

```bash
ruff check packages apps tests
pytest
cd apps/admin-web && npm run typecheck && npm run lint && npm test
```

## Design

- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Data model ADR](docs/adr/0013-postgres-system-of-record.md)
- [Budget VMs, AWS later](docs/adr/0011-budget-vms-aws-later.md)
- [Agent runtime](docs/adr/0012-agent-runtime-port.md)
- [Deploy notes (do not run them yet)](infra/deploy/README.md)
- [Execution map](MERMAID.md)
