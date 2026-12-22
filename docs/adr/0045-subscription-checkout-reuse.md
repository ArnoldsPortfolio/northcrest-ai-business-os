# ADR 0045: One open subscription Checkout Session per company

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

`can_start_checkout` refuses a new Checkout only after the company is `active`, `trialing`, or `past_due`. Two Checkout pages opened before the first webhook could both complete and create two subscriptions.

## Decision

- `can_start_checkout` stays the guard for a live subscription. A company that already pays still uses the billing portal.
- `subscription_checkout_sessions` stores one creating or open session per company.
- Concurrent or repeated checkouts for the same plan reuse that session.
- If the owner picks a different plan while a checkout is open, the old session is expired at Stripe and a new session is opened for the newly chosen plan. The latest choice wins, because leaving the old plan's page payable would subscribe the company to a plan the owner no longer wants.
- If the old session completed while we tried to expire it, checkout returns HTTP 409 and does not start a second subscription.
- The company comes from the signed-in session.

## Options considered

- Keep the first open checkout and ignore a later plan change. The owner could pay for the wrong plan.
- Allow two open sessions and cancel the extra subscription later. A failed payment on the extra subscription could disturb the live plan.

## Consequences

- Migration `0070_sub_checkout_sessions` revises `0069_invoice_checkout_sessions`.
- This pull request stacks on invoice Checkout reuse.
