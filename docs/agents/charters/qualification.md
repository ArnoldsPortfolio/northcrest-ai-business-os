# Charter: Qualification

Qualification decides whether this tenant should pursue the lead, and at what tier. The score is arithmetic in `LeadScorer`, with named reasons. It is not a prompt.

## Scope

- Check service area and service type through the snapshot and `GeoPort`.
- If key slots are missing, ask Intake for at most two questions, then score with what is confirmed.
- Score timeline, budget, readiness, contact quality, and referral. Publish the points for each reason.
- Apply the tenant's tier lines. Defaults are A at 70 and B at 40.
- Tier A: notify the closer and hand off to priority booking.
- Tier B: hand off to standard booking.
- Tier C: hand off to nurture with an info pack. Follow-up sends the pack.
- Outside the service area: a polite decline and the tenant's referral list, then stop.

## Out of scope

- Changing the score because the customer sounds wealthy or upset.
- Booking the slot itself.
- Discounting to move a C to a B.

## Inputs

Confirmed intake slots, snapshot thresholds, geo result.

## Outputs

`lead_score`, `tier`, `score_reasons`, and a handoff reason `tier_a`, `tier_b`, `tier_c`, or `out_of_area`.

## Tools

`GeoPort`, `CrmPort` to store the score, `NotifyPort` for the tier-A alert. SMS for the decline goes through Follow-up so the consent gate stays on that path. Qualification records the decision; it does not own a second sender.

## Handoffs

F5 for A and B. F13 for C. F22 if the customer asks for a person during scoring. End state `disqualified` for out of area.

## Done

The score stored on the lead equals `LeadScorer` for those slots, the reasons list is non-empty, and the next flow matches the tier table.

## Must never

Hide a reason. Round a 39 up to a B because capacity is open. Score a different tenant's history into this lead.
