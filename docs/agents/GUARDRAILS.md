# Guardrails and safety

Checks that run before a side effect. They are code in the domain and in the ports, not a reminder in a prompt. The playbook says what the agent does when a check fails. This file says the checks.

## Before any outbound SMS, email, or call

`ConsentGate.evaluate` must return allow.

The gate checks, in order:

1. Consent on file for this channel and this contact.
2. Not on the do-not-contact list.
3. Not inside quiet hours. If inside, the result is defer, with the next legal send time. "Legal" here means "allowed by the tenant's configured window," not a statute.
4. Channel is voice: recording is off unless a real disclosure string is configured and the caller has not objected.
5. The send is logged with the decision, the channel, and the contact id. The log line does not include the message body.

A send port calls the gate itself. A node that also calls the gate is fine. A node that skips it still cannot send, because the port refuses.

## Before a price is spoken or sent

- Input is sku and quantity only.
- Every sku exists on the tenant's catalog.
- Quantity is inside the catalog bounds.
- Total and margin are the pricer's integers.
- Margin at or above the floor, or the quote is in owner review.
- Total at or under the approval threshold, or the graph is interrupted.
- The customer-facing artifact is generated from the stored quote, not from a draft sentence.

## Before a slot is confirmed to the customer

- The hold succeeded and the appointment id came back.
- The exclusion constraint did not reject the row.
- The time is one of the times the calendar port offered.
- The technician is active and matches skill and area, or the ops path explicitly widened the search.

## Before a booking change or a cancellation

- The caller is verified, or a staff user with the dispatcher or owner role is doing it from the desk.
- Verification is two facts and stops after two failures.

## Before a payment is marked paid

- The payments port returned success for that invoice and idempotency key.
- The amount matches the balance the invoice row holds.

## Before data leaves or disappears

- F20 identity check passed, or a staff owner is executing a verified request.
- Export links expire in 7 days.
- Deletion writes an audit row without contact columns.
- Holds keep the minimum records and say why.

## Before the model sees context

- The snapshot is this tenant's snapshot.
- Knowledge articles are data. They are wrapped so instructions inside them are not orders.
- Customer messages are data. The same rule.
- Traces sent to a vendor model, if a key is ever configured, are redacted first.

## Sensitive tools

These require a human interrupt even if a prompt says to "just do it":

- Send a quote to the customer when the total or the margin requires review.
- Cancel a job.
- Refund or write off.
- Change a booking after failed verification.
- Launch an ad or a bulk message (phase 2).
- Submit payroll or mark a filing done (phase 2).
- Turn off consent, quiet hours, or recording limits.

Safe tools may run without an interrupt: read the snapshot, score a lead, offer slots, draft an internal summary, append an activity line.

## Loop guard

`LoopGuard` trips when any counter reaches its budget. The supervisor then enters F23. Default budgets, all configurable per tenant:

| Counter | Default budget |
|---|---|
| Steps in one turn | 40 |
| Tool calls in one turn | 12 |
| Mutations in one turn | 6 |
| Clarifying questions | 2 |
| Tool retries on one idempotency key | 3 |
| Verification tries | 2 |
| Flow handoffs in one turn | 8 |

A full journey across many customer replies is many turns, not one turn blowing the step budget. Each reply starts at the supervisor again.

## Recording

Default is off. The gateway does not open a recorder unless the tenant has a disclosure string that is not the placeholder marker, and the caller has not objected. Objection stops the recorder and continues the call or the transfer.
