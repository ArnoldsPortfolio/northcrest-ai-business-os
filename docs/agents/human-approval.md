# Human approval: when a planned action waits for a person

Think of a bank teller. Routine transactions go straight through. Large or risky ones need a manager's signature. This page says which is which.

## The rules

An agent's planned action waits in **Approvals** when any of these is true. The first row is built; the rest are the agreed policy and come in later changes.

| # | Criterion | Status |
|---|---|---|
| 1 | Money: a quote of **$500 or more** (the same line the expense approval already uses) | Built |
| 2 | Leaves the company (email, text, social post, ad spend) | Today these run on the owner's own request; held-for-approval comes next |
| 3 | Cannot be undone easily (deletes, merges, bulk edits over 10 records) | Deletes are Level 4 and always refused; bulk limit comes next |
| 4 | Commits the company (contracts, bookings, dated promises) | Contracts are Level 4 and always refused |
| 5 | Touches people's rights (no recorded consent, quiet hours) | Enforced already by the consent check on sends |
| 6 | Changes settings or access | Owner only already |
| 7 | The agent is unsure, or the request came from text inside a file or email | Next |
| 8 | Repeats or loops | Per-turn limits already stop this |
| 9 | A tool with no policy entry | Refused (the safe default) |

**Never needs approval:** reading, summarizing, drafting inside the app, adding notes or tasks.

**Never allowed for an agent, even with approval:** price changes, discounts, refunds, contract signing, deleting records (Level 4 in `permissions.py`).

## Who answers

Anyone may approve or reject what their own role could do themselves from chat (`approval_policy.can_approve`):

- Owner: everything.
- Admin: contacts, tasks, meetings, email. Not quotes.
- Dispatcher: contacts, tasks, meetings, quotes. Not email.
- Technician and platform admin: cannot answer anything in the queue.

## How long it waits

30 days. After that the item expires and the agent must ask again. Approval is tied to the exact text shown; an edit or a change after the proposal makes the approval void.

## "Always allow"

On any waiting card, **Always allow this** saves a standing note for that kind of action (table `approval_rules`, one per kind per company). It can be removed under **Always allowed** on the same page.

- For money kinds the note carries a cap: the quote just approved, rounded up to the next $100, never above **$5,000**. A quote over the cap waits again.
- A rule never covers Level 4 actions, and never covers a kind a role could not approve.
- Quotes are the only kind the gate holds today, so for the other kinds a rule is saved for when they join the gate.

## Audit

Every held, approved, rejected and expired action writes a line to the action ledger (Approvals > Activity).
