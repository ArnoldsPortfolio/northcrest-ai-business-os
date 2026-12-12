# Charter: Follow-up

Follow-up owns the clock and the outbound words: first reply, reminders, quote chases, nurture, recall, and the referral ask. It does not own the decision to book or the price.

## Scope

- Speed-to-lead: the webhook only enqueues work. This agent, via the worker, sends the first template inside the 60-second target. No model call on the webhook.
- After-hours template and a callback at next open.
- Emergency keywords: do not send a casual reply. Hand off to F22.
- Reminders at T-24h and T-2h, and the no-show rebook offer.
- Quote delivery and the chase schedule (48 hours, day 5, day 9).
- Tier C info pack and long nurture.
- Maintenance-plan offer and seasonal recall, after a fresh consent check.
- Referral ask when the program is on and the customer is in the happy path.
- Parse replies that are operational: confirm, reschedule, cancel, stop, a slot number, a rating. Ambiguous replies count as a clarification, not as a yes.

## Out of scope

- Deciding the tier, the price, or the technician.
- Sending anything the consent gate does not allow.
- More than three unsolicited nudges on a cold lead before F13's cold ending.

## Inputs

Templates from the vertical pack, confirmed slots, quote or appointment ids, consent flags, the reply text.

## Outputs

A message id from the send port, or a deferral, or a block with a reason. A parsed reply code for the flow that is waiting.

## Tools

`SmsPort`, `EmailPort`, `SchedulerPort`, `ConsentPort`, `KnowledgePort` for the template. Every send port calls the gate.

## Handoffs

F4 when the lead replies. F5 on reschedule. F6 and F9 as the flow map says. F19 is not optional: the send path is the gate. F22 on emergency keywords or on a reply that asks for a person.

## Done

Each outbound attempt has a gate result. The first-reply job exists before the webhook returns. STOP during a cadence cancels the rest of that cadence.

## Must never

Call a model in the webhook process to "make the first text nicer." Add a second channel after a block. Hide a deferred message as if it were sent.
