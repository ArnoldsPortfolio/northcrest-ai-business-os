# North Crest AI Business OS

Multi-tenant desk for home-services companies. Agents run the journey. Postgres is the system of record.

Nothing here is deployed.

## Run locally

Postgres, the API, the worker, the voice gateway, the desk, and one container per agent:

```bash
docker compose up --build
```

Open http://localhost:3000. The sign-in fields start empty. The desk does not render a demo email or password, and it does not read `DEMO_PASSWORD`, `PLATFORM_ADMIN_PASSWORD`, or a `NEXT_PUBLIC_*` credential. For the local seed, type `jordan.hale@summitpeak.example` and the `DEMO_PASSWORD` from your environment (`.env.example` names the local default). The platform admin seed account is `admin@test.com`. Its password is `PLATFORM_ADMIN_PASSWORD`, which `.env.example` leaves empty. Those values stay on the server until you type them.

Dispatch is a day, week, and month calendar. Technician jobs come from scheduled visits. Owners and dispatchers add team meetings and quarterly goals. Settings chooses which of those tabs the company sees, in what order, and which opens first. Sign in as `riley.brooks@summitpeak.example` with the same `DEMO_PASSWORD` to see only Riley's jobs.

The node canvas at `/workflows` is deprecated as of 2026-12-15 and is not the product plan. It was too complex for owners. The route is still in the tree until a cleanup pass. Owners use the agent orbs, not a graph. See [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md).

The Personal Assistant Agent is on every desk page for the owner and the dispatcher, and at `/assistant`. Leave `OPENAI_API_KEY` empty to stay in mock mode. Replies then quote this tenant's fleet counts. Set `ASSISTANT_MODEL` (default `gpt-6-luna`) only on a host that holds the key. Spoken replies use ElevenLabs when `ELEVENLABS_API_KEY` is set on the API (`ELEVENLABS_MODEL_ID` defaults to `eleven_multilingual_v2`, `ELEVENLABS_VOICE_ID` defaults to Hailey). An empty key leaves voice unavailable and the desk uses the browser's speech synthesis. The key is not sent to the browser. Listen uses the browser's speech recognition. "Auto-activate assistant when the app opens" is off until that user turns it on in Settings. Email actions send over SMTP only when `EMAIL_SMTP_HOST` and `EMAIL_FROM` are set on the API (`EMAIL_SMTP_PORT` defaults to 587; `EMAIL_SMTP_USER` and `EMAIL_SMTP_PASSWORD` are optional). Without them the assistant says email is not set up. Do not deploy.

If you already have Postgres on the host with the roles in `.env.example`:

```bash
pip install -e '.[dev]'
./scripts/dev.sh
```

`scripts/dev.sh` migrates, seeds, and starts the API and the Next.js desk. The agent containers are the compose path.

The seed also fills the North Crest desk with fictional showcase data (leads, jobs, invoices, agent activity) so a fresh environment is not empty. It runs once per company and skips any company that already has contacts. See `packages/db/northcrest_db/showcase.py`.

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

- [Agent personas and avatars](docs/requirements/agent-personas-and-avatars.md)
- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Data model ADR](docs/adr/0013-postgres-system-of-record.md)
- [Budget VMs, AWS later](docs/adr/0011-budget-vms-aws-later.md)
- [Agent runtime](docs/adr/0012-agent-runtime-port.md)
- [Workflow nodes](docs/adr/0023-langgraph-workflow-nodes.md)
- [Deploy notes (do not run them yet)](infra/deploy/README.md)
- [Execution map](MERMAID.md)
