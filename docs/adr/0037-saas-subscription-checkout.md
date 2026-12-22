# ADR 0037: Owners subscribe through Stripe Checkout and the billing portal

Date: 2026-12-21
Status: Accepted

## Context

Plan tiers already live in `tenant_entitlements`, and signed subscription webhooks can change them ([ADR 0033](0033-plan-entitlements.md)). Nothing in the product could start that subscription. Invoice Checkout (`mode=payment`) must stay the way a company collects from its own customers. The company on a request still comes from the session ([ADR 0005](0005-tenant-from-trusted-session.md)).

## Decision

- The owner, and only the owner, calls `POST /v1/subscription/checkout` with `plan_tier` of `tier_1`, `tier_2`, or `tier_3`. The route ignores any tenant id in the body. `STRIPE_PRICE_TIER_1`, `STRIPE_PRICE_TIER_2`, and `STRIPE_PRICE_TIER_3` are the Stripe Price ids. The names in the desk are Starter, Growth, and Pro.
- The company's `stripe_customer_id` is reused. The first checkout creates a Stripe customer, stores that id, and puts `tenant_id` in customer, session, and subscription metadata. Checkout uses `mode=subscription`.
- A company already in `active`, `trialing`, or `past_due` does not get a second subscription. `POST /v1/subscription/portal` opens Stripe's billing portal for the stored customer so the owner can change the card, the plan, or cancellation.
- `/settings/plan` reads `plan` or `tier` from the query string. A pricing page can link there. This change does not build that pricing page.
- `POST /v1/webhooks/stripe` keeps verifying `Stripe-Signature`. It now also handles a subscription `checkout.session.completed` and `invoice.payment_failed`. `stripe_events` records the event id. A second delivery returns `duplicate` and does not write again. A failed handler releases the id so Stripe can retry.
- A paid or trialing subscription sets the tier from the price id, or from metadata `plan_tier` when the event has no price. Cancel, delete, or expiry of that subscription returns the company to `pilot`. A failed subscription payment sets `subscription_status` to `past_due` and leaves the tier. An incomplete subscription does not change the tier. An event for some other subscription is ignored while the stored one is still live.

## Options considered

- Put the checkout route under `/v1/billing`. That prefix is the finance feature flag, so a company with finance off could not subscribe.
- Let Checkout create a second subscription and rely on the portal to cancel the first. A failed payment or an expired incomplete subscription could then wipe the live plan.
- Trust a tenant id in the checkout body. The session is the only tenant the desk is allowed to name.

## Consequences

- Invoice pay links are unchanged. Subscription checkout is a different Stripe mode and a different metadata shape.
- The billing portal has to be turned on in Stripe, and the three price ids have to be set, before an owner can finish a subscription. No live Stripe account is changed by this decision.
- The platform admin can still set a tier by hand. The next webhook for the current subscription overwrites that tier.
