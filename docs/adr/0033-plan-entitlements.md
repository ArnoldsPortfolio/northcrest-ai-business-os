# ADR 0033: Plan tiers and feature flags live in Postgres, not in the session cookie

Date: 2026-12-21
Status: Accepted

## Context

Self-signup companies start on a pilot. Paid companies need more modules and higher caps. The platform admin must change one company without a redeploy. Stripe subscription events should move a company between tiers. The company still comes from the session ([ADR 0005](0005-tenant-from-trusted-session.md)). The app role can already update its own `tenants` row, so the plan cannot live there.

## Decision

- Four tiers live in one catalog: `pilot`, `tier_1`, `tier_2`, `tier_3`. Each tier names boolean feature flags and default usage caps.
- `tenant_entitlements` stores `plan_tier` (default `pilot` when no row exists), jsonb `feature_overrides`, and optional Stripe customer and subscription ids. Forced row-level security: the app and worker roles may only read their own row. `northcrest_platform` writes any row.
- A feature flag resolves as: per-company override if present, else the tier default. A usage cap resolves as: per-company `tenant_quotas` override if non-null (0 means unlimited), else the tier default. Pilot tier defaults still read `PILOT_*` env vars.
- Staff routes for a disabled feature return HTTP 403. The desk hides those places from `/v1/me` and shows a plain unavailable note on a direct link.
- Signed Stripe events `customer.subscription.created`, `updated`, and `deleted` set `plan_tier` from `STRIPE_PRICE_TIER_1`, `_2`, and `_3`. Cancel or expiry returns the company to `pilot`. Invoice Checkout webhooks stay on the existing payment path.
- Existing companies at migration time keep `tier_3` so current desks do not lose modules. Demo seed companies are `tier_3`. New self-signups have no row and resolve as `pilot`.

## Options considered

- Put `plan_tier` on `tenants`. The app role can update that table, so a company could raise its own plan.
- Encode flags in the session cookie. A plan change would wait until the next login.
- Gate only the desk UI. A caller could still hit the API.

## Consequences

- Self-serve Checkout and the billing portal are [ADR 0037](0037-saas-subscription-checkout.md). Until those price ids are set, the platform admin can still set the tier, and webhooks apply once Stripe sends a mapped price and a tenant id or stored customer id.
- `prototype_features` stays off on every tier unless the platform admin turns it on for that company.
- Paid tier caps are hard numbers, including `tier_3`: 1,500 SMS, 5,000 emails, 20,000,000 AI tokens a month (1,000,000 a day), and 1,000 voice minutes. Pilot voice minutes stay on `PILOT_MONTHLY_VOICE_MINUTE_LIMIT` (default 0, no cap). A per-company override of 0 still means no cap.
