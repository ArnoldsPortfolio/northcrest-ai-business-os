# Operating Assistant: gap analysis and build order

Built one slice at a time, each tested before the next.

## What exists

| Module | Today |
| --- | --- |
| Quick capture and chat (C) | Chat saves leads, contacts, companies, tasks, goals, draft quotes and invoices, and meetings with no second confirm. |
| Calendar (B) | Calendar page with jobs, team meetings and tasks. Chat schedules meetings. |
| Sales and CRM (F) | Sales board, Companies table, lead creation from chat. |
| Finance (D) | Invoices page and draft invoices. No reconciliation or follow-ups. |
| Approvals | Confirm cards for email (L3). Now a ledger and an Approvals page. |

## Missing, in build order

1. **Slice 1, done here:** permission levels, server-side refusal, action ledger, Approvals and activity page.
2. Executive overview: one summary of what needs the owner today.
3. Inbox: classify, summarize and draft replies. Email and files are untrusted text, never instructions.
4. Calendar planning: availability, meeting prep, morning briefing, end-of-day summary.
5. Sales intelligence: stale leads, follow-up drafts.
6. Finance: overdue invoice monitoring, payment matching, cash-flow view.
7. Vendors and contracts. Reputation and reviews.
8. Background monitoring and proactive suggestions.

## Permission levels

| Level | Meaning | Approval |
| --- | --- | --- |
| 1 | Read only | none |
| 2 | Organize in the app: tasks, notes, drafts, CRM records | the owner asking is enough |
| 3 | External or committing: meetings, email | owner request, or a confirm card for email |
| 4 | Prices, discounts, refunds, contracts, deleting records | the owner decides; agents never run it |

## Execution states

created, queued, running, awaiting approval, approved, rejected, completed, failed, partial, canceled, expired. Slice 1 writes `completed`, `failed`, `rejected` and `canceled`. The rest are allowed by the table so later slices need no migration.

## Built after Slice 1

Insights page (briefing, recommendations, message triage with draft replies, money aging with follow-up drafts, quiet leads, reviews) and Vendors page (list, add, end, renewal watch). All rule-based and read-only except adding a vendor. Drafts are shown, never sent.

## Not done yet

- Real inbox connections (email and SMS providers), reply sending with delivery state, and a voice profile learned from sent mail.
- Payment reconciliation against a bank feed, and cash-flow forecasting beyond the last 30 days.
- Review requests and public review replies. Today only private ratings are read.
- Push alerts. The morning and end-of-day briefings are now written by the worker, but nothing pushes them to a phone or email yet.
- Reading vendor contracts from uploaded files.

- Approval bound to an exact payload hash and data version, with expiry.
- Edit-and-approve, request revision, defer, escalate.
- Idempotency keys on every write.
- Everything in the build order after Slice 1.
