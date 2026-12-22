# ADR 0044: One open Checkout Session per unpaid invoice

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

`GET /v1/pay/{token}` created a new Stripe Checkout Session on every visit. Two tabs could both be paid. A part payment that changed the balance also left the old session payable for the previous amount.

## Decision

- `invoice_checkout_sessions` stores the live session for an invoice: generation, Stripe id, URL, amount in cents, and status `creating`, `open`, `expired`, or `complete`.
- The pay route locks the invoice row, then reuses the open session when Stripe still reports it open and the amount still matches.
- If the amount changed or the session expired, the old session is expired at Stripe before a new one is created. The create key includes the generation so a retry of that generation stays idempotent.
- A session that Stripe reports paid is marked `complete`. The pay page thanks the customer and does not open a new charge.
- If expire fails, the adapter retrieves the session again. A paid session stops the new charge. An still-open session is an error, not a second payable page.
- The company comes from `app_resolve_pay_token`, never from the request body.

## Options considered

- Rely only on the Idempotency-Key. Two tabs with the same amount would share a session for 24 hours, but a changed balance or an expired replay would still leave a second payable session.
- Expire every visit and create again. That still races two tabs.

## Consequences

- Concurrent opens wait on the invoice lock, so they share one creating or open row.
- Migration `0069_invoice_checkout_sessions` revises `0068_stripe_event_processing`.
- This pull request stacks on the Idempotency-Key change and the webhook recovery migration.
