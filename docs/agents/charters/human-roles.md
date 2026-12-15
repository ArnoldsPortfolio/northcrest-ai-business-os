# Charter: Human roles

These are people. Agents prepare work and pause. They do not imitate these decisions.

The product's staff roles are owner, admin, dispatcher, technician, and North Crest platform admin. The flow map also names an ops manager, a bookkeeper, a payroll provider, an HR lead, and a platform engineer. In v1 the owner, the admin, and the dispatcher cover ops. Bookkeeper, payroll, and HR lead matter when F16 and F17 are built. The platform admin covers the platform engineer for onboarding. Company role checks go through one staff policy. See [ADR 0030](../../adr/0030-team-member-access.md).

## Owner

- Approves or rejects quotes over the threshold or under the margin floor. May edit quantities. The server re-prices after the edit.
- Receives the digest and urgent alerts.
- Sets hours, service area, catalog, thresholds, quiet hours, and users.
- Sets which dispatch calendar tabs the company sees, their order, and which tab opens first. A dispatcher may save that same company layout.
- Decides write-off versus collections when the balance is over the limit.
- Takes the private recovery call when a rating is under 4.
- Signs off go-live for their tenant.
- Cannot turn off consent, row-level security, or the safety escalation from a text message. Those changes, where the product allows them at all, are explicit settings with an audit row, and consent and isolation are not optional settings.

## Admin

- Works the lead list and the schedule: meetings, goals, and the dispatch board.
- Can update job status for the company.
- Can read the workflow canvas and its run state. Cannot edit, activate, or delete a workflow.
- Cannot invite people, remove people, or change roles.
- Cannot open invoices, quotes, or other money records.
- Cannot turn off consent or row-level security.

## Dispatcher

- Works the inbox, the pipeline, and the dispatch calendar: every technician's scheduled jobs, team meetings, and quarterly goals.
- Handles escalations that are not reserved for the owner (payment disputes and write-offs stay with the owner).
- Can reschedule through the same scheduling tools the agent uses, including the conflict constraint.
- Can drive the mock call and mock SMS simulators.
- Cannot change the price book or approve an over-threshold quote.

## Technician

- Sees their own scheduled jobs on the dispatch calendar, the checklist, photos, and time. Other technicians' visits stay off that board.
- Can mark travel, arrival, and completion, and can flag extra work. Extra work becomes a change order. It is not an invoice line until the customer accepts.
- Cannot read other technicians' customers, quote margins, or tenant settings.

## Platform admin

- Creates a tenant, runs the isolation test, and stays blocked when the test fails.
- Sees adapter health for the tenant they are onboarding.
- Does not get a cross-tenant customer browser in v1.
- Every create and go-live action writes an audit row with ids only.

## Ops manager, bookkeeper, payroll, HR lead

When those flows are turned on, the same rule holds: the agent drafts, the named person approves, and the product stores the person's user id on the decision. A missing person leaves the task open. It does not default to yes.

## What every human owes the system

- Close the task with an outcome the supervisor understands: approved, rejected, handled, callback, or cancelled.
- Do not type a card number into the inbox.
- If they send a customer a message from the desk, the consent gate still runs.

## Done, for a human step

The paused flow has resumed or has a recorded end, the task is closed, and the customer-facing promise the agent already made is either kept or explicitly corrected by the person.
