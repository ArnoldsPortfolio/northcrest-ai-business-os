# ADR 0007: Postgres outbox and scheduler; no Redis in v1

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

Sending SMS, writing a calendar event, and charging a deposit must not happen halfway inside a request that then crashes. They also must not happen inside the webhook that has to answer in under a second. A hundred tenants will produce reminders and retries in bursts. A new queue product would add a bill and another failure domain.

## Decision

- State changes and the intent to do something outside the process commit in one database transaction. The intent is an `outbox` row with an idempotency key.
- The worker claims pending rows with `FOR UPDATE SKIP LOCKED`, delivers them through the port, and marks them sent. A retry uses the same idempotency key. Backoff for tool failures follows F23: 2 seconds, 8 seconds, 30 seconds, up to three tries, then dead-letter.
- Time-based work (the 60-second first reply, T-24h and T-2h reminders, quote chases, nurture) is `scheduled_work`. The webhook inserts the row and returns. The worker runs it when `run_at` is due.
- Each poll takes a bounded batch and will not take the whole batch from one tenant.
- Dead-lettered work that affects a booking, a payment, or an emergency also opens an escalation task (F22).
- v1 does not add Redis, SQS, or a separate queue vendor.

## Options considered

- Do the side effect in the request. Simple, and a crash after the send and before the commit double-sends or loses the record.
- Redis or a hosted queue. Useful later if the worker cannot keep up. It is a second datastore to operate inside a tight budget, and the volume at 100 small tenants does not require it yet.

## Consequences

- Delivery is at least once. Consumers and vendor calls must be idempotent.
- The speed-to-lead path can acknowledge the webhook without a model call, which is the F2 rule.
- Observability includes outbox age and dead-letter count per tenant. Those are the signals that would justify a future queue.
