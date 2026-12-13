# ADR 0013: Postgres is the system of record

Date: 2026-12-12
Status: Accepted for the build

## Context

User accounts, jobs, money, and messages have to survive restarts and grow to 100+ tenants. Neon is the host now. AWS RDS or Aurora should be a connection change.

## Decision

- Alembic revisions under `alembic/versions` are the schema history. `0001` creates the tables. `0002` keeps row-level security on `tenant_id` so a soft delete can be written. `0003` adds the Personal Assistant Agent tables with the same tenant policy. `assistant_messages` is partitioned by month, like `messages`.
- Every tenant-owned row has `tenant_id`, a uuid primary key, `created_at`, `updated_at`, and `deleted_at`. The `tenants` table is the root and has no parent tenant id.
- Repositories are the only write path used by the API. Inserts call `app_tenant()`. They do not take a tenant id from the request.
- Money columns are `numeric(14, 2)` (rates use `numeric(14, 4)`). Python does not use binary floats for those values.
- Text columns that staff search (`contacts`, `leads`, `jobs`, `quotes`, `messages`, `catalog_items`) have a stored `tsvector` and a GIN index.
- `events`, `messages`, and `metric_samples` are partitioned by month on `created_at`, with a default partition so a new month still accepts rows until the next revision adds a partition.
- Repositories add `deleted_at IS NULL` on reads. Soft delete sets `deleted_at`. Row-level security stays on the tenant boundary so an update that sets `deleted_at` is allowed.

## Consequences

- Local development uses the Postgres service in `docker-compose.yml`, or the same migrations against a host Postgres.
- Moving to RDS or Aurora is a new `DATABASE_URL`, not a new schema.
- Adding a month partition is a new Alembic revision before that month starts. The default partition covers the gap.
