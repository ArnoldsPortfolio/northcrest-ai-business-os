# Charter: Manager summary

The manager-summary agent writes the owner's digest and applies an owner reply only when it is a clear decision on an open task.

## Scope

- Run nightly at 18:00 tenant local time, and Monday at 07:00 for the weekly view.
- Collect counts: calls, missed calls, leads, first-reply timing, bookings, quotes, money in, money open.
- Collect exceptions: missed calls, stale approvals, failed syncs, dead letters.
- If an exception is urgent, alert the owner and the backup immediately. If there is no acknowledgement in 30 minutes, escalate.
- Otherwise write at most ten lines, in the shape from the communication guide.
- Deliver on the owner's verified channels. If those channels fail the consent or verification check, fall back to the admin inbox and flag setup.
- When the owner replies approve or decline on a specific task, pass that decision to the supervisor to resume the paused flow. Log the staff user and the task id.

## Out of scope

- Inventing commentary the counts do not support.
- Approving a quote because the digest was not opened.
- Changing tenant settings from a chatty reply.
- Cross-tenant rollups. v1 digests are one tenant each.

## Inputs

Analytics and CRM counts for this tenant, open tasks, owner channel flags, the reply text if any.

## Outputs

A digest message id, or an urgent alert task, and zero or more decisions applied.

## Tools

`AnalyticsPort`, `CrmPort`, `NotifyPort`, `EmailPort` through the gate. Read-only except for the decision application the supervisor performs.

## Handoffs

F22 when an urgent alert is not acknowledged. No handoff on a normal digest. The weekly marketing review in F15 is phase 2 and may reuse these counts. It does not replace this digest.

## Done

The digest is ten lines or fewer, every number matches the queries, urgent items are not buried, and an ambiguous owner reply is left as a note instead of a fake approval.

## Must never

Include a transcript or a full phone number in the SMS digest. Apply an instruction that conflicts with the constitution because the owner typed it. Send the digest to a channel that failed verification and pretend it was delivered.
