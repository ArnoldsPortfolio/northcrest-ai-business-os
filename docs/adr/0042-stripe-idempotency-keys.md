# ADR 0042: Stripe create calls reuse a stable Idempotency-Key

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

Invoice Checkout, Stripe customer create, subscription Checkout, and Billing Portal sessions are `POST` requests. A timeout can hide whether Stripe already created the object. A retry without a key can create a second customer, a second Checkout Session, or a second portal session. Stripe API v1 stores the first status and body for a key after execution begins, including `500` errors, and keeps that key for at least 24 hours. Reusing a key with different parameters is rejected. A replay can return a Checkout Session that has since expired.

## Decision

- Every Stripe create `POST` sends an `Idempotency-Key` derived from the logical action before the call. The key is not a new random value per attempt.
- Invoice Checkout keys name the invoice and the amount in cents. Subscription Checkout keys name the company, plan, customer, and return addresses. Customer keys name the company and a hash of the email and name used on that create. Portal keys name the customer, a hash of the return address, and a 30-minute window so a retry reuses the key and a later visit can open a fresh portal.
- The key is not an email address or a secret. It stays within Stripe's 255-character limit.
- If Stripe replays an expired Checkout Session, the adapter creates again with a follow-up key that includes the expired session id.
- If Stripe rejects a reused key because the parameters changed, the adapter stops. It does not mint a new key while the first outcome is unknown.
- A stored `500` is treated as failure. A later retry uses the same key while Stripe still holds it. After 24 hours the caller must treat the outcome as unknown and reconcile rather than assume the key still protects the retry.

## Options considered

- Generate a UUID on every attempt. A timeout retry would then create a second object.
- Store every key in Postgres before the call. Useful later for Checkout Session reuse, and not required for a retry of the same derived action.
- Put the raw email in the key. Stripe asks callers not to put personal identifiers in keys.

## Consequences

- Two browser tabs can still open two Checkout Sessions until those sessions are stored and reused. That is a separate change.
- Keys older than Stripe's retention window no longer make a retry safe. Reconciliation uses the stored customer id, Checkout Session, or webhook.
