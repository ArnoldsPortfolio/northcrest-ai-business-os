# Errors, retries, and fallbacks

F23 is the flow. This is the behavior every agent follows so F23 is not a surprise.

## Classify first

The port returns a typed error. The supervisor classifies from that type, not from a substring in a message.

| Type | Retry? | Next |
|---|---|---|
| `timeout`, `unavailable`, `rate_limited` | Yes | Backoff 2s, 8s, 30s, same idempotency key |
| `unauthorized` | No | Mark the adapter unhealthy. Ask the tenant to reconnect. Pause that port |
| `invalid` | No | Ask the customer or the staff user to correct the input, once. Then a person if it is still wrong |
| Anything else | No | Dead-letter |

Three tries total for a retryable error. The counter does not reset because the agent reworded the request.

## What the customer experiences

- During retries the voice agent says it is still checking, once. It does not narrate each backoff.
- After a dead-letter: "I can't complete that right now. Someone from the team will follow up."
- If the failure touches a booking, a payment, or an emergency, F22 opens a task in the same step as the dead-letter.
- A failed first SMS falls back to email only when email consent exists. Otherwise it becomes a task, not a silent drop.

## Idempotency

- Lead create: unique `(tenant_id, external_id)`.
- Outbox and scheduled work: the same key on every retry.
- Payments: the same key, so a retry cannot double-charge.
- Calendar hold: a second hold for the same command returns the existing hold or a conflict. It does not stack two visits.

## Fallback order

1. Retry the same port if the error is retryable.
2. Use the flow's named fallback (email after SMS, next calendar window, next on-call contact).
3. Dead-letter and tell the customer the safe sentence.
4. Escalate if the impact list matches.

There is no fallback that invents a successful tool result.

## Worker failures

If the worker dies mid-batch, the transaction rolls back the claim and the row stays pending. Delivery is at least once. Ports must tolerate a duplicate delivery with the same idempotency key.

A poisoned row that fails three times sits in `dead` until a person hits retry in the inbox or the platform admin retries it. Automatic retry does not continue overnight.

## Agent behavior while a port is unhealthy

The specialist sees the unhealthy flag on the snapshot refresh. It does not keep calling that port. It tells the customer the safe sentence and opens a task if the step was customer-facing. Settings shows the owner which connection failed, without the secret.
