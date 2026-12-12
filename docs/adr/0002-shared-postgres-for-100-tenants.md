# ADR 0002: One Postgres database, row-level security, shaped for 100+ tenants

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

v1 must support 100 or more tenants. The hosting budget is about $100–$300 a month on Neon. Tenant isolation has to be real: two companies can have the same customer phone number and must never see each other's rows. Getting isolation wrong is expensive to undo. So is picking a database-per-tenant layout and then operating a hundred databases on this budget.

The product also needs background work (reminders, quote chases, outbox delivery), per-tenant rate limits, and per-tenant configuration (hours, price book, quiet hours, approval threshold, vertical pack).

## Decision

Use one Neon Postgres database for all tenants.

Isolation:

- Every tenant-owned table has `tenant_id` and `FORCE ROW LEVEL SECURITY`.
- The API connects as a role that cannot bypass RLS.
- The tenancy package is the only code that sets the session variable `app.tenant_id`, and it sets it from the authenticated staff session or from a trusted channel fact (dialed number, form key, or webhook key id).
- Inserts and updates take `tenant_id` from `current_setting('app.tenant_id')`. A tenant id in a JSON body or in model output is ignored.
- If the setting is missing, policies match zero rows.
- Login and channel lookup use narrow security-definer functions. They return the tenant stored on the user or the channel key. They do not accept a tenant id as an argument.
- The worker role is the only role that can read across tenants, and only to claim queue rows. Before it writes domain data it sets the session tenant to that row's tenant. The API never uses the worker role.

Shape for 100+ tenants:

- Indexes lead with `tenant_id`. Hot paths also index the column the screen filters on: phone, external id, status, `created_at`, appointment time.
- Leads are unique on `(tenant_id, external_id)` so a retried webhook does not create a second lead.
- Appointments use a GiST exclusion constraint on `(tenant_id, technician_id, time range)` for statuses that occupy the technician (held, booked, in progress). Overlapping holds fail in the database.
- Money is integer cents. Primary keys are UUIDs.
- Two queues live in Postgres: `outbox` for side effects that must leave the process, and `scheduled_work` for reminders and chases. The worker claims with `FOR UPDATE SKIP LOCKED`. Each poll caps how many rows it takes from a single tenant so one busy company cannot starve the others.
- Rate limits are rows in `tenant_rate_windows`, primary key `(tenant_id, bucket, window_start)`. The limit numbers come from the tenant config.
- Each tenant has a config document merged over the home-services vertical pack: hours, service area, price book, quiet hours, score thresholds, margin floor, approval threshold, deposit rule, rate limits, emergency keywords, referral program on or off.
- At the start of a call or thread the brain loads one business snapshot and keeps it on the conversation. The API may cache that snapshot in process memory with a short TTL. There is no Redis in v1.
- The append-only `events` table is indexed by `(tenant_id, occurred_at)`. It stays one table at launch. Partition by month only after Neon shows the table is large enough to matter. A hundred small tenants do not need partitions on day one.
- The API and the worker use Neon's pooler and small connection pools.

Per-tenant configuration is data. A new company is a tenant row, a vertical pack selection, and adapter settings. It is not a deploy.

## Options considered

- A database per tenant gives stronger isolation and turns every migration, backup, and pool into a hundred-way operation. That does not fit the budget or the timeline.
- A schema per tenant has the same operational cost with weaker tooling.
- Application `WHERE tenant_id = ...` filters, with no RLS, leak the first time a query forgets the predicate. RLS is the backstop even though repositories also rely on the session setting.

## Consequences

- Every request runs inside a transaction that has set the tenant, including tests.
- The isolation test seeds two tenants that share a phone number and a contact name and proves neither query returns the other's rows.
- A platform admin does not get a silent global `SELECT`. Creating a tenant is an audited function. After it returns, the session switches to the new tenant.
- Cross-tenant analytics for North Crest itself are out of v1. If they are added later they are an explicit audited path.
- Queue fairness and rate limits are part of the data design, not an afterthought once a tenant gets noisy.
- Skipping Redis keeps the running cost inside the budget. If the worker falls behind, the first lever is the worker's poll and the per-tenant cap, not a new datastore.
