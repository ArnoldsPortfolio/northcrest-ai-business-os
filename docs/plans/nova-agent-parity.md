# Plan: bring the "Nova" CRM-agent features into the Personal Assistant

Source: the video notes the owner supplied (Overview and Key Features Demonstrated only). Nothing else from that file is in scope.
Status: decision made (A, confirm each action). Phases 1 to 5 built. Phases 6 and 7 are open. Phase 3 receipts link only to the calendar; contacts and tasks have no page yet.

## 1. Comparison

| Feature in the video | Today in this app | Verdict |
|---|---|---|
| Voice-controlled agent, speak and it answers and acts | Voice gateway, speech to text, ElevenLabs voices, `VoiceChat`, listen and speak in the chat | **Have** the talking. **Gap:** acting (see below) |
| Lives inside the CRM, direct access to business data | Read tools over leads, quotes, invoices, appointments, escalations, jobs, reviews, payments; fleet counts and metrics | **Have, read-only** |
| Several different requests in one conversation | The turn graph already loops over tool calls (limit 40). Only read tools exist to chain | **Partial** |
| Performs actions, not just chat | None. The assistant is read-only by design: it must not send, book, price, or move money. The only write path is `OwnerSend`, an owner-confirmed send from a draft in the UI | **Missing** |
| Admin automation: add contacts, schedule, create tasks, send emails | Tables exist (`contacts`, `appointments`, `scheduled_work`, `escalation_tasks`, `outbox`). No assistant tool writes any of them. There is no general task list. No email provider adapter exists (consent and message log only) | **Missing** |
| Lead management and follow-up | `list_leads`, follow-up suggestions, follow-up drafts the owner reviews | **Partial.** Can read and suggest; cannot update a lead or schedule a follow-up |
| Email with dynamic data plus generated content | Drafts are written in chat and reviewed in `SendConfirm`. Nothing composes from calendar data. Nothing delivers | **Partial** |
| Answers business metrics, with honest limits | Metrics render as tables; tools are read-only; unavailable tools say why. No aggregate for revenue this month or best-selling item | **Partial** |
| Confirms and reports what it completed | "Started: ..." recap and suggestion tiles. No receipt per action, no link to the record | **Partial** |

## 2. The one decision this plan needs from Arnold

Today the assistant's policy forbids sending, booking and changing records. Nova's whole point is that it does those. Options:

- **A (recommended): act with a confirm.** Every write shows an action card; the owner taps Confirm. The `human_interrupt` gate and `governed_actions` table already model this.
- **B: act without a confirm** for low-risk writes only (add contact, create task). Anything that reaches a customer (email, SMS) always confirms.
- **C: stay read-only.** Skip phases 1 to 4.

The plan below assumes **A**, with B as a later setting. Outbound messages keep the consent check; the consent and recording wording stays a marked placeholder for counsel.

## 3. Phases

**Phase 0. Decisions (no code).** Pick A, B or C. Pick an email provider. Decide the calendar scope: this app's own appointments only, or an outside calendar.

**Phase 1. Write tools behind a confirm.**
- Add tools: `add_contact`, `create_appointment`, `create_task`. Each returns a proposed action, never writes directly.
- Add a general `tasks` table (title, due date, status, linked contact). Today only escalation tasks exist.
- Action card in the chat: what will change, Confirm and Cancel. Confirm runs the write and records a governed action and an audit row.
- Tests: the tool never writes without a confirm; role check (owner only); duplicate-safe.

**Phase 2. Chain several requests in one turn.**
- One message with many asks produces one batch card with a line per action and "Confirm all" or per-line confirm.
- Keep the 40-step graph limit. Add an eval case that mirrors the demo: contact, meeting, task, email and a sales question in one message.

**Phase 3. Receipts and "verify it happened".**
- After a confirm, the assistant replies with a table of what was done, each row linking to the contact, calendar entry or task.
- Failures are listed, not hidden.

**Phase 4. Email with dynamic data.**
- Add an email port and one provider adapter. The send goes through `OwnerSend` (owner, consent, message log) and the existing `outbox` worker.
- Add a `week_agenda` read tool so a draft can include next week's appointments. Generated text (such as a quote of the day) is just model text in the draft.

**Phase 5. Honest data limits and richer queries.**
- Add `revenue_for_period` and `top_sellers` read tools. Support this month first; say plainly "I only have X" when asked for more, naming what is missing.
- Keep tables for every metric answer.

**Phase 6. Voice for actions.**
- Let a spoken multi-request fill the batch card. Confirm by tap, or by voice ("yes, confirm all") only once Arnold approves voice confirms.

**Phase 7. Docs and checks.** Update `docs/architecture/ARCHITECTURE.md`, its C4 diagrams, the assistant policy docs under `docs/agents/`, and regenerate `MERMAID.md`. Update the assistant's limits text, which currently says it never sends or books.

## 4. Suggested order and size

| Phase | Size | Depends on |
|---|---|---|
| 0 Decisions | Small | Arnold |
| 1 Write tools and confirm card | Large | 0 |
| 2 Chained requests | Medium | 1 |
| 3 Receipts | Small | 1 |
| 5 Data queries | Small | none, can go first |
| 4 Email | Large | 0, 1 |
| 6 Voice actions | Medium | 2 |
| 7 Docs | Small | each phase |

Quick wins that need no decision: phase 5 and the receipt table from phase 3.

## 5. Out of scope

Hosting cost, the "own your CRM" pitch and selling CRMs are business themes, not product features. They are not planned here.
