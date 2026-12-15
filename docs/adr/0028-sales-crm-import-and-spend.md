# ADR 0028: Sales CRM, operator import, and marketing spend

Date: 2026-12-15
Status: Proposed. Arnold set the consent rule in the next section on 2026-12-15. This pull request does not change product code and does not deploy.

The build spec is [docs/sales-crm-import-and-spend.md](../sales-crm-import-and-spend.md).

## Non-negotiable rule

Arnold, 2026-12-15. This rule is not a setting, not a phase that can be skipped, and not a flag.

An imported contact is never texted, emailed, or called by any workflow (F1–F23) or any agent until consent is recorded for that channel. A recorded grant has all four of these on one live `consent_records` row: `granted` true, a non-empty `source`, a timestamp, and a non-empty `proof`. Missing any one of them is not consent.

Import marks every contact row `consent=unknown`. Unknown means no grant row. Import does not insert `granted=true`. A consent, opt-in, or "yes" cell in the file is stored as a claim on the import row and is not a grant.

Enforcement is in two places. Both are required.

1. The send port. SMS, email, and voice each go through one guard before the mock or any later adapter. The guard reads the grant row for the session tenant. If that channel is not granted, the send returns `sent: false` and `reason: no_consent`, and nothing is added to the sent list, the outbox, or an outbound `messages` row. The guard's signature has no override, force, skip, or owner-approval parameter. `owner_approves` does not grant consent. `disable_consent` stays forbidden.
2. The verifier. `PolicyEngine` blocks every send kind unless the facts for that channel came from the same grant lookup. A caller-supplied `sms_consent: true` or `email_consent: true` is ignored. Omitting the flag is a block. An explicit false is a block.

There is no UI-only check and no override flag. The inbox simulator's direct insert of an outbound message is not a send port. Phase 3 routes that insert through the guard. The proving tests ship in that same change, before any import route is registered. The test list is in the spec. A send to an imported contact with no grant is blocked on SMS, email, and voice.

The words a customer sees when someone later records consent stay the legal placeholder. This rule does not invent that sentence. TCPA is the reason the block exists. Counsel still supplies the customer-facing text.

A contact matched on phone or email keeps grants already on file. Import does not revoke them and does not add one. A file that claims consent for a new contact still leaves that contact unknown.

## Context

What exists today, read from this repository. Nothing below is a planned table.

**Leads.** `leads` is in `alembic/versions/0001_initial.sql`: `source`, `campaign`, `status` (free text, no check), `score`, `tier`, `external_id`, `problem`, `postal_code`, `budget_amount`, `contact_id`. Unique `(tenant_id, external_id)` where the external id is set and the row is live. Revision `0009_workflow_engine.py` adds `leads.assigned_user_id`. `LeadRepository.insert` in `packages/db/northcrest_db/repositories.py` writes status `open`. `save_score` sets status `qualified`. `DbCrm` in `packages/workflows/northcrest_workflows/f1/db_ports.py` also inserts `open`, then sets the score and `assigned_user_id` to the earliest `users` row with role `owner`. There is no `lost_reason`, no `contacted_at`, and no stage column. The desk query in `DeskRepository.leads` returns status, tier, score, problem, source, and the contact name. It does not return the owner, the campaign, or an amount.

**Pipeline on the desk.** `apps/admin-web/app/(desk)/pipeline/page.tsx` loads `GET /v1/jobs` and groups jobs into `scheduled`, `quoted`, `in_progress`, `paid`, `lost`. Seed jobs use `scheduled` and `quoted` (`packages/db/northcrest_db/seed.py`). `jobs.status` has no check constraint. The architecture screen list in `docs/architecture/ARCHITECTURE.md` section 9.3 describes a wider kanban (new, qualified, quoted, awaiting approval, scheduled, in progress, paid, lost) and says moving a card calls the API. The page does not move cards and does not read `leads`. Nav label is Pipeline (`apps/admin-web/features/shell/nav.ts`). There is no Sales item and no `app/(desk)/sales` route.

**Quotes.** Table `quotes` and `quote_lines` exist. A quote has `contact_id`, `status`, `total_amount numeric(14,2)`, `margin_bps`, `needs_review`. No `lead_id`. Seed statuses are `needs_review` and `accepted`. `GET /v1/quotes` returns the list through `_desk_list` with no money redaction. There is no quotes page. `QuotePricer` in `packages/core-domain/northcrest_core/quoting.py` prices SKU and quantity. `QuotingModule` (`packages/workflows/northcrest_workflows/flows/quoting.py`) returns a status in memory and does not insert a quote. F7 and F8 in the architecture describe approval, delivery, and closed-lost. That behavior is not stored on `quotes`.

**Invoices and payments.** `invoices` has `contact_id`, `job_id`, `status`, `total_amount`, `balance_amount`, `due_on`. No `quote_id`. Seed statuses are `day_7` and `paid`. `GET /v1/invoices` redacts money for role `technician` via `redact_money` in `packages/core-domain/northcrest_core/visibility.py`. The invoices page is `RecordList` (`apps/admin-web/app/(desk)/invoices/page.tsx`). `payments` exists. `PostgresFleetRead` selects it. No application insert writes a payment. F10 (`flows/invoice.py`) computes a balance in memory and does not insert an invoice.

**KPIs.** `GET /v1/dashboard` returns lead count, open jobs, quotes in `needs_review`, open escalations, agent metrics, activity, and the latest leads (`DeskRepository.counts`). `kpisFromDashboard` in `apps/admin-web/features/metrics/adapters/api-metrics-adapter.ts` shows tasks run, success rate, average latency, open leads, quotes waiting, and escalations. The mock adapter invents deltas. The architecture dashboard sentence names speed-to-lead and money outstanding. Neither is computed. Business requirements list speed-to-lead, quotes sent and accepted, and deposits collected, and say numeric targets are not set (`docs/BUSINESS_REQUIREMENTS_RECORD.md`).

**Owner.** `assigned_user_id` is the only owner column. The inbox (`apps/admin-web/app/(desk)/inbox/page.tsx`) shows name, problem, status, and tier. The simulator (`POST /v1/simulator/leads`) sets graph state `sms_consent` true, source `simulator`, and inserts an outbound `messages` row with `blocked` false without reading `consent_records`.

**Consent today.** `consent_records` is phone, channel, `granted` boolean, timestamps. No source, no proof, no email, no contact id. Seed inserts one SMS grant for a fictional phone. `ConsentGate` in `packages/core-domain/northcrest_core/consent.py` blocks when `consented` is false. `MemoryConsent` defaults a missing phone to false and ignores the channel argument. The harness gate in `packages/harness/northcrest_harness/gates.py` does the opposite: `delivery_channel` treats a missing `sms_consent` or `email_consent` as allowed (`is not False`), and `_facts` defaults both flags to true. `PolicyEngine._send_blocked` blocks only when a flag is explicitly false (`packages/governance/northcrest_governance/engine.py`). Send kinds are `send_sms`, `send_email`, `outbound_call`, `send_nudge`, `queue_message`, `send_payment_link`, and `bulk_message`. `disable_consent` is always denied. `MockChannel.send` records the send and does not ask consent (`packages/harness/northcrest_harness/registry.py`). `test_missing_consent_does_not_send` passes both flags as false. `test_email_fallback_is_still_a_mock` expects an email send when SMS is false and email consent is absent. That is the hole this rule closes.

**Appointments.** `appointments_no_overlap` is an exclusion constraint on tenant, technician, and the half-open time range, for status `held`, `booked`, or `in_progress` (`alembic/versions/0001_initial.sql`). `DispatchCalendarStore` reads appointments. It does not insert them. The in-memory calendar hold returns a conflict. The SQL constraint is what import must catch. Team meetings are a different table and are not in the constraint.

**Marketing and attribution.** `leads.source` and `leads.campaign` are free text. Seed values include `web`, `call`, and campaign `summer-ac`. F1 defaults source `web_form`. There is no spend table joined to those columns. F15 (`flows/campaign.py`) reads `spend_cents` and `cap_cents` from the workflow state and does not persist them. `usage_charges` is model cost (`ADR 0019`). `config.vendor_spend_cents` defaults to 0 for mocked telephony (`ADR 0014`). `AdsPort` is named on the F15 catalog entry and in `docs/agents/charters/campaign.md`. There is no `AdsPort` class.

**Import.** No CSV parser, no XLSX parser, no upload route, and no import table. F18's design sentence says a future onboarding step imports profile, services, hours, area, and price book. That step is not code.

**Tenancy and roles.** Tenant id comes from the staff session (`ADR 0005`). Roles are owner, dispatcher, technician, and platform admin (`ADR 0010`, check constraint on `users.role`). `DispatchAccess` allows owner and dispatcher to change the calendar. `audit_log` stores actor, action, and subject id, and has no contact columns. `reject_body_tenant` drops a tenant id on a body.

**Hosting constraints for this design.** One API process (`ADR 0001`). No new service, no new environment variable, no new auth, no billing change, and no Neon plan change. Postgres stays the system of record (`ADR 0013`). Money stays `numeric(14,2)`.

## Decision

Ship three features in the existing API and the existing desk. Reuse `leads`, `contacts`, `quotes`, `invoices`, `payments`, `appointments`, `consent_records`, and `audit_log`. Do not add a second CRM database or a deals table.

1. **Sales CRM.** A desk section at `/sales` for owner and dispatcher. It lists each lead with source, campaign, stage, owner (`assigned_user_id`), amounts joined from quotes and invoices, dates, and lost reason. Stage is a new column, `new | contacted | quoted | won | lost`. `leads.status` stays the capture word (`open`, `qualified`) so F1 does not get overwritten. KPIs are defined in the spec. They read these tables. They do not invent a parallel fact table.
2. **Operator import.** CSV and XLSX into leads or into appointments, from the same section. Column mapping, preview, validation, phone and email dedupe, dry run, per-row errors, idempotent re-import, size limits, tenant from the session only, owner or dispatcher only, and an audit row. Appointment conflicts are reported. The existing row is not updated. The consent rule above is part of this feature, not a follow-up.
3. **Marketing spend.** Rows of channel, campaign, date, and amount, entered by hand or by the same importer. Cost per lead, CAC, and ROAS join spend to `leads.source` and `leads.campaign` by exact normalized text. Ad-platform APIs stay behind the name `AdsPort` and are not built here.

Classes live in `packages/sales`, `packages/imports`, and `packages/spend`, one responsibility each, two levels deep. The API process constructs the ports. The desk calls ports in `features/sales`. A screen does not compute a rate that the API did not return.

Build order, smallest money slice first, with the consent gate before any import route exists:

1. Read-only Sales list and the KPIs that existing columns can support: lead count by source, collected invoice money, open quote totals.
2. Stage, lost reason, dates, `quotes.lead_id`, and the rates that need them.
3. Consent guard, verifier facts, and the proving tests. The import routes are not registered in this slice.
4. Lead import.
5. Appointment import.
6. Manual spend and the ratios.
7. Spend CSV through the same importer.
8. Ad-platform adapters. Out of this ADR. No new environment variable for them.

## Options considered

- A new `deals` table that copies lead, quote, and invoice amounts. Rejected. The amounts already live on `quotes` and `invoices`. A copy will drift.
- Putting `new | contacted | quoted | won | lost` into `leads.status`. Rejected for this record. That column is already `open` and `qualified`. One column cannot be both without a migration that rewrites F1.
- Blocking sends only in the Sales screen. Rejected. F2, the verifier, and `MockChannel` do not read that screen. The hole is `is not False`.
- An override flag for the owner. Rejected. Arnold forbade it.
- Treating a "consent = yes" column as a grant. Rejected. A spreadsheet is not proof.
- Calling ad-platform APIs in the first spend slice. Rejected. That needs credentials this record is not allowed to add, and F15 already refuses an unapproved launch.

## Consequences

- Phase 3 changes the meaning of a missing consent flag from "send" to "block". Harness tests that pass `sms_consent: true` without a grant row have to pass a grant through the lookup double, or expect a block.
- A `consent_records` row with `granted` true and an empty source or proof is not a grant after phase 3. The local seed row is updated in that migration with a fictional source and proof so the demo contact stays granted. Live rows with empty proof, if any, stop counting until a person records proof. There is no grandfather flag.
- `import_rows.consent` is constrained to `unknown`.
- Import of appointments uses a savepoint. An exclusion violation is a conflict row, not an update.
- Technician and platform admin receive 403 on the new routes. Hiding the nav item is not the control (`ADR 0010`).
- Personal Assistant work stays in its own pull requests. This record does not change `packages/assistant`. The consent rule still applies if a later change gives that agent a customer send port. Today it has none (`ADR 0015`, `ADR 0027`).

## May be wrong / trade-offs

Each piece has its own section in the spec. The choices that cut across them:

- Two boards. `/pipeline` stays the job board. `/sales` is the lead board. A quoted job and a quoted lead are not the same row. Joining them only by `contact_id` can attach the wrong quote when a contact has two.
- Exact source text will not match spend until people use the same spelling. `web` and `web_form` are both in the code today. The ratios show unmatched spend rather than guessing a synonym.
- Partial commit of a file (good rows in, bad rows listed) can leave a half-imported list. All-or-nothing avoids that and blocks a useful file on one bad row. The spec recommends partial commit after a dry run. Arnold can reverse that.
- Requiring proof on the seed grant keeps local SMS working and is still a demo string, not a customer consent. Leaving the seed empty would make the inbox simulator block, which is the safer demo and a worse click-through.
