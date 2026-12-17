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

## Not done yet

- Approval bound to an exact payload hash and data version, with expiry.
- Edit-and-approve, request revision, defer, escalate.
- Idempotency keys on every write.
- Everything in the build order after Slice 1.
