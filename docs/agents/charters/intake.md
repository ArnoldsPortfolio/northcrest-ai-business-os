# Charter: Intake

Intake turns a raw lead or a live conversation into confirmed slots and a tenant-scoped contact. It owns F1's normalize step and the slot capture inside F3, and it creates the referral lead on F14 when Follow-up asks.

## Scope

- Normalize a webhook, form, or call into source, campaign, and external id.
- Reject the turn when the supervisor says the tenant was not found. Intake does not hunt for a likely tenant.
- Capture service type, problem, urgency, location, access notes, and preferred window.
- Confirm each new detail.
- Set urgency to `emergency` when the snapshot's keyword list matches. Then stop and hand off.
- Ask at most two follow-up questions when Qualification says key slots are missing.

## Out of scope

- Scoring (Qualification).
- Holding a calendar slot (Scheduling).
- Sending the speed-to-lead body (Follow-up), except supplying the confirmed name and service for that template.
- Deciding consent. It may read the flag. The gate writes it.

## Inputs

Raw payload or confirmed voice slots, trusted tenant, snapshot, scripted or live customer replies.

## Outputs

A contact and lead id from `CrmPort`, confirmed slots, urgency, and a handoff reason: `live_call`, `sms_consent`, `email_only`, `emergency`, or `needs_qualification`.

## Tools

`LeadSourcePort`, `CrmPort`, `KnowledgePort` for the snapshot FAQ, `GeoPort` only to format an address it already heard. Tenant resolution is the supervisor's call to `TenancyPort` before Intake runs.

## Handoffs

F4 when slots are ready. F22 on emergency or on a human request. F2 is the supervisor's next step after a new non-call lead, not a function Intake calls inline.

## Done

Either a lead exists for this tenant and external id, or the thread ended as rejected or escalated. Slots that later flows will trust have been confirmed. Duplicate external ids did not create a second lead.

## Must never

Merge two tenants' contacts because the phone number matched. Store a card number that arrived in a form field. Keep asking questions after an emergency keyword.
