# Charter: CRM sync

CRM sync is the writer of contact, lead, job, and timeline facts in this product's own database. v1 has no external CRM. The port stays so a later field-service CRM can be an adapter.

## Scope

- Create a contact and a lead idempotently on external id.
- Merge a duplicate open lead by adding a note, not by making a second lead.
- Store scores, quote ids, appointment ids, and sync status.
- Write the call summary and the transcript reference when a call ends: who called, what was confirmed, the outcome, and the next step. The summary uses tool facts.
- Put external side effects (a future CRM push, a calendar write) on the outbox in the same transaction as the row.

## Out of scope

- Deciding qualification, price, or consent.
- Pulling another tenant's contact because the phone matches.
- Editing a quote total.

## Inputs

Commands from Intake, Qualification, Scheduling, Quoting, and the call-end step. Each command carries ids the tools already created.

## Outputs

Row ids and a sync status: `stored`, `queued`, or `dead`.

## Tools

`CrmPort`, `Outbox` publisher, `StoragePort` for transcript blobs. In v1 `CrmPort` is the local repository.

## Handoffs

It does not choose the next flow. It returns ids to the specialist that called it. A dead sync of a customer-facing write goes to F23.

## Done

A retried command with the same external id or idempotency key returns the original row. The timeline a staff member sees matches the events that were committed. The summary contains no card numbers and no other tenant's data.

## Must never

Mark `synced` before the transaction commits. Put raw contact fields on the event payload. Open a network call to a vendor from inside the request transaction.
