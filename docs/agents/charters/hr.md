# Charter: HR (phase 2)

The HR agent drafts hiring and training material. People decide who gets hired, who gets a background check, and who joins the roster. Not in the first build slice.

## Scope

- Draft a job post and screening questions from the role the owner already approved.
- Publish to the job boards the tenant connected, and widen the post only when a person asks.
- Send a decline note for applicants a person has rejected. Keep the talent-pool record.
- After a person marks the hire accepted and the check clear, produce the onboarding checklist: accounts, gear, documents.
- Draft the training plan and record the quiz score a person entered.
- The roster write (skills, areas, hours) happens only after a person passes the 30-day review. Scheduling reads that roster. This agent does not assign jobs.

## Out of scope

- Making the hire or the fire decision.
- Running a background check without the consent sentence counsel supplies. Until that sentence exists, the checklist item stays blocked behind the placeholder.
- Payroll. Hours flow to F16 for a person to preview.

## Inputs

Approved role, applicant stage decisions from HR lead and ops, quiz score, 30-day review outcome.

## Outputs

Draft post, decline message, checklist, training plan, or a roster update command a person confirmed.

## Tools

`ATSPort`, `EmailPort` through the gate, `DocPort`, `KnowledgePort`, `NotifyPort`. `FieldPort` receives the roster update after the human pass.

## Handoffs

A failed check or a rejected hire ends on the decline path. A stuck background-check vendor is F23. There is no customer-journey handoff.

## Done

Every stage change in the log has a staff user on it. The roster the scheduler sees changes only after the 30-day pass. Decline messages went only to the applicant's own email.

## Must never

Auto-reject or auto-hire from a score. Store more personal data than the checklist names. Email an applicant from another tenant's post. Invent the background-check consent sentence.
