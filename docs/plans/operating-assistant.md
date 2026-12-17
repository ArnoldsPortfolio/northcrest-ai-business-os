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

## Built since

Approval binding to the exact text with expiry, edit and approve, and defer. Idempotency keys on chat saves. Payment matching (owner applies one match at a time), a 30 day cash estimate, review reply and rating-request drafts, and an `add_vendor` chat tool.

## Not done yet, and why

- Real inbox connections, reply sending with delivery state, and a voice profile learned from sent mail. These need email and SMS provider accounts and keys.
- A bank feed for payment matching. Matching works on payments already in the app.
- Public review replies and review requests with a link. These need a review site account.
- Phone push or SMS for the briefing. Needs a provider.
- Reading vendor contracts from uploaded files.
- Escalating a card to another person. There is only one approver role (the owner).
- Idempotency keys on the confirm-card path and on direct form saves. The card path is already once-only by row lock.
