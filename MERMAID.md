# Repository execution map

Generated from the files in this branch. Paths below are the ones that exist. Flows F5–F23 are specified in the architecture and drawn in Flow Studio. The compiled LangGraph in code today is the lead-capture graph in `packages/agents/northcrest_agents/lead_graph.py`. The other specialist containers boot and answer `/run`. They do not yet own their full subgraphs.

## Static dependencies

```mermaid
flowchart LR
  web["apps/admin-web"] --> api["apps/api/northcrest_api/main.py"]
  api --> brain["packages/agents/northcrest_agents/lead_graph.py"]
  api --> repos["packages/db/northcrest_db/repositories.py"]
  api --> tenancy["packages/tenancy/northcrest_tenancy/binding.py"]
  repos --> pg[("Postgres")]
  alembic["alembic/versions/0001_initial.sql"] --> pg
  agents["packages/agents"] --> ports["packages/ports/northcrest_ports/protocols.py"]
  adapters["packages/adapters"] --> ports
  api --> adapters
```

Confirmed: the API imports the brain, repositories, and tenancy package. Agents do not import adapters. The voice gateway does not import the database.

## Runtime: sign in and load the desk

```mermaid
flowchart TD
  login["POST /v1/session/login"] --> auth["apps/api/northcrest_api/auth.py issue_token"]
  auth --> fn["app_authenticate SQL"]
  fn --> cookie["nc_session cookie"]
  dash["GET /v1/dashboard"] --> me["read_token"]
  me --> tx["packages/db/northcrest_db/session.py tenant_connection"]
  tx --> desk["DeskRepository"]
  desk --> pg[("Postgres RLS")]
```

Confirmed by `tests/test_api.py` and `tests/test_postgres.py`.

## Runtime: simulated lead

```mermaid
flowchart TD
  form["Inbox form"] --> proxy["apps/admin-web/app/api/backend/[...path]/route.ts"]
  proxy --> sim["POST /v1/simulator/leads"]
  sim --> graph["lead_graph.py build_lead_graph"]
  graph --> score["LeadScorer"]
  score --> contact["ContactRepository.insert"]
  contact --> lead["LeadRepository.insert"]
  lead --> msg["MessageRepository.insert"]
  msg --> event["EventRepository.insert"]
  event --> pg[("messages and events partitions")]
```

The body `tenant_id` is ignored. `reject_body_tenant` keeps the session tenant. Confirmed by `test_simulated_lead_ignores_body_tenant`.

## Agent containers

```mermaid
flowchart LR
  compose["docker-compose.yml"] --> api["api"]
  compose --> worker["worker northcrest_worker/main.py"]
  compose --> voice["apps/voice-gateway/src/server.js"]
  compose --> intake["agent-intake serve.py"]
  compose --> quote["agent-quoting serve.py"]
  api --> pg[("postgres:16")]
  worker --> pg
```

Confirmed as files. Not deployed. `HttpAgentRuntime` is the swap point for AWS later.

## Data

```mermaid
flowchart TD
  rev["alembic 0001 and 0002"] --> tables["uuid keys, numeric money, deleted_at, tsvector"]
  tables --> parts["events, messages, metric_samples RANGE partitions"]
  tables --> rls["RLS USING tenant_id = app_tenant"]
```

## File index

| Path | Responsibility |
|---|---|
| `alembic/versions/0001_initial.sql` | Schema |
| `alembic/versions/0002_rls_allows_soft_delete.py` | RLS stays on tenant id so soft delete can commit |
| `packages/db/northcrest_db/repositories.py` | Desk and lead repositories |
| `packages/db/northcrest_db/seed.py` | Fictional demo data |
| `packages/core-domain/northcrest_core/scoring.py` | Lead score |
| `packages/core-domain/northcrest_core/quoting.py` | Catalog pricing |
| `packages/core-domain/northcrest_core/consent.py` | Consent and quiet hours |
| `packages/agents/northcrest_agents/lead_graph.py` | LangGraph lead capture |
| `packages/agents/northcrest_agents/studio.py` | Flow Studio graph |
| `packages/agents/northcrest_agents/serve.py` | Per-agent HTTP process |
| `apps/api/northcrest_api/main.py` | HTTP API |
| `apps/admin-web/app/(desk)/dashboard/page.tsx` | Metrics and fleet feed |
| `apps/admin-web/app/(desk)/studio/page.tsx` | 2D and 3D studio |
| `docker-compose.yml` | Local multi-container run |
| `docs/adr/0013-postgres-system-of-record.md` | Data decision |

## Maintenance

When a route, table, or agent container is added, update this file and `docs/architecture/ARCHITECTURE.md` in the same change. Do not invent a path that has no file.

## Coverage limits

Specialist subgraphs F5–F23 are in the studio map and the architecture. They are not each a compiled `StateGraph` yet. The lead graph, repositories, RLS, and the desk are the paths exercised by tests.
