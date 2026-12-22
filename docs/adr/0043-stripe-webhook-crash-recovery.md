# ADR 0043: Stripe webhook events stay retryable until handling finishes

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

`POST /v1/webhooks/stripe` stored the event id in `stripe_events` before handling. A later delivery of the same id returned `duplicate` and HTTP 200. If the process died after the insert and before `finish` or `release`, Stripe's retry looked like a duplicate and the payment or plan change was never applied. A second worker that arrived while the first was still handling also received HTTP 200, which told Stripe to stop retrying.

## Decision

- `stripe_events.status` is `processing`, `done`, or `failed`. `claimed_at` is the lease token for the worker that owns the row.
- A new event is inserted as `processing`. A `done` event returns `duplicate` and HTTP 200.
- A `failed` event, or a `processing` event whose lease is older than 60 seconds, can be claimed again.
- While another worker still holds a fresh lease, the webhook returns HTTP 409 so Stripe retries. It does not return success.
- A handler exception marks the row `failed` so the next retry does not wait for the lease.
- `finish` and `release` match the lease token, so a late worker cannot mark another worker's claim done.
- Migration `0068_stripe_event_processing` treats existing rows with a non-empty `result` as `done`. Existing rows with an empty `result` become `failed`, because that is the crash leftover: claimed, never finished.

## Options considered

- Delete the row on crash only. A process kill never runs that delete.
- Keep returning HTTP 200 for an in-flight duplicate. Stripe would stop retrying if the first worker then died.
- Treat every existing empty-result row as done. A payment lost to a crash before this change would stay lost.

## Consequences

- Invoice payment recording is still guarded by unique `payments.external_id`, so a retry after a crash that happened after the payment write does not double-count.
- Revisions `0066` and `0067` are left unused for other planned work. This migration revises `0065_user_avatars`.
