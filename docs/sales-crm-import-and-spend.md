# Sales CRM, operator import, and marketing spend

Status: proposal. Arnold approves before any of this is built. The pull request that adds this file does not change product code.

Parent decision: [ADR 0028](adr/0028-sales-crm-import-and-spend.md). Tenant binding is [ADR 0005](adr/0005-tenant-from-trusted-session.md). Roles are [ADR 0010](adr/0010-staff-sessions-and-roles.md). Money and migrations are [ADR 0013](adr/0013-postgres-system-of-record.md). Quote prices stay on the server ([ADR 0006](adr/0006-server-side-catalog-pricing.md)).

## Shared rules

The work stays in the API process and the desk. There is no new service, environment variable, auth system, billing change, or Neon plan change.

Each class does one thing. A parser does not write a lead. A KPI function does not read the session. A send guard does not decide the stage. Nesting stays at two levels: the package, then the class file.

| Package | Classes |
|---|---|
| `packages/sales` | `SalesAccess`, `LeadStage`, `SalesReader`, `SalesKpis` |
| `packages/imports` | `ImportAccess`, `FileParser`, `ColumnMap`, `RowValidator`, `ContactDedupe`, `ImportPreview`, `ImportCommit`, `AppointmentConflicts` |
| `packages/spend` | `SpendAccess`, `SpendEntry`, `SpendRatios` |
| `packages/core-domain` | `ConsentLookup`, `ConsentWriter` (the gate that already exists stays) |
| `packages/harness` and `packages/governance` | `SendGuard` in front of `MockChannel`. Verifier facts come from `ConsentLookup`. |

Ports, constructed in `apps/api`. A class does not open its own connection.

| Port | Role |
|---|---|
| `SalesReadPort` | Leads, quotes, invoices, and payments for the session tenant. |
| `SalesStagePort` | One stage change, with the lost reason and the timestamps. |
| `ConsentLookupPort` | Whether one channel is granted. Read only. |
| `ConsentWriterPort` | Insert one grant. Import does not receive this port. |
| `SendPort` | SMS, email, or voice. The guard sits in front. |
| `ImportStorePort` | Batches, rows, and the audit insert. |
| `AppointmentPort` | Insert one appointment or return the exclusion conflict. |
| `SpendPort` | Insert and list spend rows. |

The tenant id comes from the staff session. `reject_body_tenant` runs on every body. Repositories call `app_tenant()`. A tenant id, slug, or company cell in a file is not a field the mapper can select. It is reported as ignored.

`SalesAccess`, `ImportAccess`, and `SpendAccess` allow `owner` and `dispatcher` only, the same pair as `DispatchAccess.MANAGERS`. Technician and platform admin get 403 from the route. The nav hides Sales from them. The route is the control.

Technician money redaction stays `redact_money`. The new routes do not need it for a technician because the technician is refused. Owner and dispatcher see amounts.

Customer-facing consent, recording, quiet-hours, fee, and deletion sentences stay the marked placeholders. This spec does not write them.

## Non-negotiable consent rule

Arnold, 2026-12-15. Repeated here so the build does not depend on the ADR being open beside it.

Imported contacts are never texted, emailed, or called by any workflow or any agent until that channel has a recorded grant. A grant is one live `consent_records` row with `granted` true, non-empty `source`, non-empty `proof`, and `created_at`. Unknown is the absence of that row. Import writes `consent=unknown` on every import row and writes no grant.

No override flag. Not on the guard, not on the verifier, not on the route, not in tenant config. `owner_approves` does not grant consent. A file cell that says yes is a claim, stored on `import_rows.file_claim`, and is not copied onto `consent_records`.

### Why the current gates are not this rule

- `packages/harness/northcrest_harness/gates.py` `delivery_channel` treats a missing flag as allowed (`is not False`). `_facts` sets `sms_consent` and `email_consent` to true when the state omits them.
- `PolicyEngine._send_blocked` returns true only when a flag is explicitly false.
- `MockChannel.send` appends to `sent` and does not ask.
- `POST /v1/simulator/leads` inserts an outbound `messages` row with `blocked` false and sets `sms_consent` true in graph state. That insert is not a send port.
- `MemoryConsent` defaults a missing phone to false, which is the safe direction, and then ignores the channel, so an email grant cannot be represented.

`tests/test_harness_flows.py` `test_missing_consent_does_not_send` sets both flags false. It does not prove that an omitted flag blocks. `test_email_fallback_is_still_a_mock` expects a send when email consent is omitted. That test is updated in phase 3 so the omitted flag blocks.

### Columns on `consent_records`

Add nullable `contact_id`, nullable `email`, `source text not null default ''`, and `proof text not null default ''`. Do not add a check constraint that would fail the migration on an unexpected existing channel. The lookup allow-list is `sms`, `email`, and `voice`.

`ConsentLookup.granted(channel, phone, email, contact_id)` returns true only when a live row matches the channel and the phone digits, the lowercased email, or the contact id, and `granted` is true, and `source` and `proof` are non-empty. Any other result is not granted. The method takes no consent flag and no override.

`ConsentWriter.record(...)` refuses an empty source or an empty proof. It inserts `granted` true and lets `created_at` default to now. Import does not take a `ConsentWriter`.

A row that is already `granted` true with empty source or proof stops counting. The migration sets the seed row's source to `seed_demo` and its proof to `local-only` so the fictional Summit Peak contact in `seed.py` still has a demo grant. That string is not customer-facing policy. Live rows, if any, are not backfilled. A person records proof. There is no grandfather flag.

### Send guard

`SendGuard.deliver(channel, to, body, lookup)` calls `ConsentLookup` for that channel. On failure it returns `{sent: false, reason: no_consent}` and does not call the inner channel, does not append `sent`, does not insert an outbound message, and does not insert an outbox row. Extra keys `override`, `force`, `skip_consent`, and `owner_approves` raise a typed refusal before the lookup. The inner channel is `MockChannel` until a real adapter exists. Production F2 tools are the guard, not a bare `MockChannel`.

The simulator insert in `apps/api/northcrest_api/main.py` goes through `SendGuard` in the same change. With no grant, the stored message has `blocked` true and `block_reason` `no_consent`. The simulator does not set `sms_consent` true. A staff member can record a grant only by an explicit action that calls `ConsentWriter` with source `staff_simulator` and proof equal to the staff user id. That control defaults off. It is a grant, not an override.

### Verifier

`_facts` stops defaulting either flag to true. For `send_sms`, `send_nudge`, and a `queue_message` whose channel is sms, the fact is the lookup for `sms`. For `send_email` and an email queue, the lookup is `email`. For `outbound_call`, the lookup is `voice`. For `send_payment_link` and `bulk_message`, every targeted channel must be granted. `bulk_message` with one unknown recipient blocks the whole bulk. It does not send the granted subset.

`_send_blocked` blocks a send kind when the lookup fact is not true. An explicit false still blocks. An omitted flag blocks. A true flag that the caller put on the state, with no grant row, blocks, because the verifier does not read that flag.

`disable_consent` stays in the always-deny set.

Quiet hours and STOP stay as they are. A grant does not skip quiet hours. STOP still wins.

### Tests that prove the block

These land in phase 3, in `tests/test_import_consent.py`, against the guard and the verifier. They are red on today's code. The import routes are registered only after they are green.

| Test | Proves |
|---|---|
| `test_import_row_consent_is_unknown_and_writes_no_grant` | A committed lead row has `consent=unknown`. `consent_records` for that contact is empty. A file cell `yes` is on `file_claim` only. |
| `test_sms_to_imported_contact_is_blocked` | `SendGuard` on sms returns `no_consent`. `MockChannel.sent` is empty. |
| `test_email_to_imported_contact_is_blocked` | Same for email. |
| `test_call_to_imported_contact_is_blocked` | Same for voice (`outbound_call`). |
| `test_omitted_flag_does_not_send` | State with phone and email and no consent keys does not send. This replaces the hole in `delivery_channel`. |
| `test_true_flag_without_a_row_does_not_send` | `sms_consent: true` in state, no grant row, `sent` empty. |
| `test_owner_approves_does_not_grant_consent` | `owner_approves: true` still returns `no_consent`. |
| `test_override_key_is_refused` | A body or message that includes `override`, `force`, or `skip_consent` is refused and sends nothing. |
| `test_verifier_blocks_send_sms_email_and_call` | `PolicyEngine` denies `send_sms`, `send_email`, and `outbound_call` when the lookup is unknown. |
| `test_grant_without_proof_does_not_allow` | `granted` true, empty proof, still blocked. |
| `test_grant_allows_only_that_channel` | A full SMS grant (source, proof, timestamp) allows SMS and still blocks email and voice. |
| `test_bulk_blocks_when_one_recipient_is_unknown` | No send, including to the granted recipients. |
| `test_simulator_does_not_insert_an_unblocked_message` | The inbox simulator path stores `blocked` true when the contact has no grant. |
| `test_f2_production_tools_use_the_guard` | The tool dict F2 runs with in the API is a `SendGuard`, and a bare `MockChannel.send` is not what that route calls. |
| `test_matched_contact_keeps_an_existing_grant` | Dedupe onto a contact that already has a full SMS grant does not add a grant and does not delete one. SMS may proceed. Email still blocks if it has no grant. |
| `test_import_does_not_enqueue_a_send` | Commit writes no outbox row, no `scheduled_work` row, and does not start F2. |

`test_email_fallback_is_still_a_mock` is updated so an omitted `email_consent` does not send. Happy-path harness tests that should still send pass a lookup double that returns a grant. They do not pass a boolean as the grant.

TCPA. The block is the product rule. The sentence shown to a customer when a person later records consent is still the placeholder for Arnold or his counsel. Do not ship a drafted disclosure as if it were that advice.

## 1. Sales CRM

### What it reuses

`leads`, `contacts`, `quotes`, `quote_lines`, `invoices`, `payments`, `users` (the owner), `jobs` only as a link from an invoice's `job_id`. No `deals` table. `/pipeline` stays the job board in `pipeline/page.tsx`.

### Columns added in phase 2

On `leads`:

- `stage text not null default 'new'` with a check for `new`, `contacted`, `quoted`, `won`, `lost`.
- `lost_reason text not null default ''`.
- `contacted_at`, `quoted_at`, `closed_at`, all nullable timestamps.

On `quotes`: nullable `lead_id` referencing `leads`. Existing quotes stay unlinked until a person attaches one. The migration does not guess.

`leads.status` is left as F1 writes it (`open`, then `qualified`). The Sales board reads `stage`.

Existing leads get `stage=new`. The migration does not mark them won because an invoice exists for the same contact. That join is wrong often enough to be a report, not a backfill.

### Desk

One nav item, Sales, href `/sales`, owner and dispatcher. Three tabs in `features/sales`: Pipeline, Import, Spend. The pipeline tab is a table, not a second copy of the job kanban. Columns: name, phone, email, source, campaign, stage, owner name, created, contacted, closed, lost reason, quote total, invoice total, balance. A row opens the quotes and invoices for that contact. Stage changes call `POST /v1/sales/leads/{id}/stage`. Lost requires a non-empty `lost_reason`. Won and lost set `closed_at`. Contacted sets `contacted_at` if it is empty. Quoted sets `quoted_at` if it is empty. The API rejects a stage outside the five words.

Owner assignment sets `assigned_user_id` to a live user in this tenant whose role is owner or dispatcher. The client does not send a tenant id.

### KPI definitions

The API returns these. The desk does not recompute them. A window is `created_at` of the lead, or `spent_on` for spend, defaulting to the last 30 days in the tenant timezone. Arnold has not set numeric targets. The screen shows the number and not a pass or fail.

| KPI | Formula in phase 1 (existing columns) | Formula once stage exists |
|---|---|---|
| Lead count by source | Count of live leads grouped by `lower(trim(source))`. | Same. |
| Speed-to-lead | Not shown. There is no first-contact timestamp, and `messages` are not linked to a lead. | Median of `contacted_at - created_at` for leads where `contacted_at` is set. Null when none are contacted. Not zero. |
| Contact rate | Not shown. | Leads with `contacted_at` set, divided by leads in the window. |
| Quote rate | Count of live quotes divided by live leads. A contact with two quotes counts twice. The label says so. | Leads whose stage is `quoted`, `won`, or `lost` and that have at least one live quote, divided by leads. |
| Close rate | Not shown. Won and lost are not stored. | `won / (won + lost)` in the window. Null when both are zero. |
| Average deal size | Average of `quotes.total_amount` for live quotes. This is an average quote, and the label says so. | Average of `quotes.total_amount` for quotes linked to a lead in stage `won`. Quotes with no link are excluded. |
| Revenue | Sum of `invoices.total_amount - invoices.balance_amount` for live invoices. Seed then shows 89.00 collected and 420.00 still open. `payments` is empty of writers, so it is not the numerator. | Same. |
| Pipeline value | Sum of `quotes.total_amount` where status is not `accepted`. | Sum of linked quote totals for leads whose stage is `new`, `contacted`, or `quoted`. |
| Cycle time | Not shown. | Median of `closed_at - created_at` for `won` and `lost`. |
| Cost per lead, CAC, ROAS | Not shown until spend rows exist. | Defined in section 3. |

`SalesKpis` is a pure function of the rows `SalesReader` already loaded. It does not query. `SalesReader` runs one query for the list and one for the totals.

### Phased build

1. `GET /v1/sales` and the pipeline tab. Phase 1 columns of the KPI table only. No stage writer. This is the money slice: collected invoice money and open quote totals are visible from seed data.
2. The columns above, `quotes.lead_id`, stage changes, and the rest of the KPI table except the spend ratios.

### Test plan

- A technician and a platform admin get 403. An owner gets the seed leads for that tenant only. The other seed tenant's lead is absent.
- A body that includes `tenant_id` does not change the session tenant.
- Phase 1 revenue for the Summit Peak seed is 89.00, and pipeline value includes the quote that is not `accepted` (6800.00) and excludes the accepted 89.00 quote.
- Lead count by source groups `web` and `call` separately. `web_form` is not folded into `web`.
- Moving a lead to `lost` without a reason is rejected and does not set `closed_at`.
- Moving to `lost` with a reason sets `closed_at` and does not change `leads.status`.
- F1 still inserts `status=open`. The new lead's stage is `new`.
- A technician cannot read `/v1/sales` even though `GET /v1/quotes` today does not redact. This spec does not change that older route.

### May be wrong / trade-offs

Leaving `leads.status` next to `stage` means the board and F1 can disagree: a lead can be `qualified` and still `new`. Overwriting `status` would make one column and would force every F1 reader to learn the new words. The split is the smaller change. It will confuse a report that filters on `status` and expects `won`.

Joining money by `contact_id` until `lead_id` is filled attributes every quote for that person to every lead. Phase 1 labels those amounts as contact amounts. Phase 2 prefers `lead_id` and shows contact amounts only when the link is missing.

Average deal size in phase 1 is an average quote because nothing is marked won. Shipping it under the name "deal size" would be a lie. The phase 1 label is average quote.

Revenue ignores `payments` because nothing writes that table. If a later slice records payments, revenue should move to the sum of successful payment amounts and this formula becomes the thing that is wrong. Do not add that writer inside the Sales read slice.

Speed-to-lead uses the staff stage change, not the F2 send, until a successful send also stamps `contacted_at`. A blocked send must not stamp it. Stamping on the first attempt would make a refused text look like contact.

Close rate uses won and lost, not won divided by all leads. A quiet month of new leads would crush the second formula. Arnold may want the second one. The screen can show both later. It ships the first.

## 2. Operator import

### Routes

All of them require owner or dispatcher, session tenant, and a file or a batch id. No tenant field.

| Route | Effect |
|---|---|
| `POST /v1/imports/preview` | Parse, map, validate, dedupe. No database write. |
| `POST /v1/imports/dry-run` | Same checks, plus `import_batches` and `import_rows`, status `dry_run`, one `audit_log` row `import.dry_run`. No leads, appointments, spend, grants, outbox, or messages. |
| `POST /v1/imports/commit` | Writes the valid rows for a dry-run batch. Audit action `import.commit`. |

Preview is stateless so a mapping experiment does not fill `audit_log`. Dry run is the recorded rehearsal. Commit refuses a batch that is not `dry_run` or not this tenant.

### Files

CSV is the stdlib `csv` module, UTF-8, first row headers. XLSX is one new pinned dependency, read-only, first sheet, no macros. `.xlsm` and `.xls` are rejected. If Arnold refuses the dependency, phase 4 ships CSV only and XLSX stays in the spec.

Limits, both required: 2_000_000 bytes and 1_000 data rows. The byte check happens before parse. A sheet whose uncompressed size cannot be known cheaply is rejected when the decoded row cap is hit, and the batch is `rejected` with no domain writes. Preview returns at most 20 rows plus the error counts for the rest.

### Mapping

`ColumnMap` takes the headers and a dict of header to field. The field lists are closed.

- Leads: `full_name`, `phone`, `email`, `source`, `campaign`, `problem`, `postal_code`, `budget_amount`, `external_id`, `stage`, `lost_reason`, `quote_total`. `full_name` is required. Phone or email is required. Stage defaults to `new`. `won` and `lost` are allowed so a history file can land. `lost` still requires `lost_reason`.
- Appointments: `technician_name`, `starts_at`, `ends_at`, `title`, optional `phone`, `email`, `status`. Status defaults to `booked` and must be one of the appointment check values. `technician_name` matches `technicians.full_name` in this tenant, exact after trim. Zero or two matches is a row error. Import does not create technicians.
- Spend: `channel`, `amount`, `spent_on`, optional `campaign`, `external_id`, `note`.

Unknown headers are listed as ignored, including anything named tenant, company, consent, opt-in, or sms.

### Validation, dedupe, conflicts

`RowValidator` checks types, the stage list, money as `numeric(14,2)`, and timestamps with a timezone. A bare local time uses the tenant timezone and says so on the preview.

`ContactDedupe` matches inside the file and against live contacts. Phone match is digits only, full string, not "last 10". Email match is trimmed and lowercased. The same phone and email pointing at two different contacts is a row error. A match reuses the contact and does not overwrite name, phone, or email. It does not change `consent_records`.

Lead idempotency uses the existing unique `(tenant_id, external_id)` on leads. A second commit of the same external id updates empty problem, postal code, source, and campaign only when the stored value is blank. It does not move stage backward from `won` or `lost`. It does not change consent. The file's `external_id`, when mapped, is that key. When it is absent, the key is `import-` plus the batch id and the row number, and a re-import of the same file hash and the same mapping returns the original batch instead of minting new keys.

`import_batches` is unique on tenant, content sha256, target, and mapping sha256 while the row is live. A repeat commit returns the stored result and writes nothing new. `audit_log` still records the repeat with the same subject id.

`import_rows.consent` is `text not null default 'unknown'` with a check that it equals `unknown`.

Appointments. `AppointmentConflicts` pre-checks the technician's live `held`, `booked`, and `in_progress` rows, and the other valid rows in the same file. Commit inserts inside a savepoint. `ExclusionViolation` from `appointments_no_overlap` becomes outcome `conflict` with the existing appointment id when the pre-check found it. The existing appointment is not updated, not deleted, and not moved. `cancelled` and `no_show` are outside the constraint. Import still defaults to `booked` so a file cannot cancel a visit by overlapping it. Team meetings are not written.

Per-row outcomes: `valid`, `error`, `duplicate`, `conflict`, `imported`, `skipped`. Commit writes the valid rows and skips the others. The response lists every error and conflict. A dry run is what the operator reads before that partial write.

`audit_log` gets actor = staff user id, action as above, subject = batch id. No phone, email, or name in that row. The personal data stays on `import_rows`, which has `tenant_id`, forced row-level security, and `deleted_at`. A later F20 deletion includes `import_rows`. This spec does not build F20.

### Phased build

3. The consent rule and its tests. No import route.
4. Lead target: preview, dry run, commit, dedupe, idempotency, the unknown mark.
5. Appointment target and conflict reporting.

Spend CSV is phase 7, after manual spend, and it uses this importer with target `spend`. Spend rows are not contacts and do not get a consent mark.

### Test plan

Consent tests in the table above are part of this feature even though they land in phase 3.

- A 2_000_001 byte file is rejected and writes no batch.
- Row 1_001 is rejected and writes no leads.
- A technician's commit is 403 and writes nothing.
- A `tenant_id` column is ignored. Both tenants' later lead counts stay apart.
- Two rows with the same phone produce one contact and two leads only when both external ids are new. The second row of an exact duplicate external id is `duplicate`.
- Phone `17025550101` does not match `7025550101`. The spec's exact digit rule is what the test locks. Arnold can change the rule. The test is the place that will show it.
- Dry run writes rows and audit, and writes no lead.
- Commit after dry run writes the lead at stage `new` unless the file said otherwise, with `consent` unknown.
- A second commit of the same bytes and mapping returns the same batch id and does not add a lead.
- An overlapping booked appointment is `conflict`. The original `starts_at` is unchanged.
- A row that overlaps another row in the same file is `conflict` for the later row. The first row imports.
- Commit does not insert `consent_records`, outbox, or an outbound message.

### May be wrong / trade-offs

Partial commit can leave a file half applied. All-or-nothing is easier to explain and throws away 999 good rows for one bad phone. Dry run is the mitigation. If Arnold wants all-or-nothing, commit becomes a single transaction that rolls back on any error outcome, and conflicts count as errors.

Exact phone digits will miss a leading `1`. Matching on the last 10 digits will also merge two different countries. The spec picks the miss over the merge.

Reusing a contact that already has a grant means a later F2 run can text them. The rule forbids contact without a recorded grant. It does not forbid contact when the grant is already there. Import does not start that run.

Historical `won` rows in a file set stage and do not send. They also have no quote row unless `quote_total` is mapped, in which case commit inserts one quote linked by `lead_id` with status `accepted`, priced from the cell and not from the catalog. That bypasses `QuotePricer` on purpose: a history file is a record of what was charged, not a new price. The trade-off is a quote the catalog cannot explain. The row stores `needs_review` false and title `Imported`. Arnold may prefer to put the amount only on the lead and not create a quote. Phase 4 then has no average-deal numerator until someone links a quote. The spec creates the quote so the won amount is visible in the KPI that already reads `quotes`.

XLSX in-process can use memory on a hostile sheet. The byte cap and the row cap are the bound. A worker queue would also bound it and would be a second process this record does not add.

`quote_total` on a `new` lead does not create a quote. Only `won` does. Otherwise every inquiry becomes pipeline value.

## 3. Marketing spend

### What it reuses

`leads.source` and `leads.campaign`. The Sales KPIs. The import batch tables when the file target is `spend`. F15's `spend_cents` state is left alone. This table does not feed the campaign module in this spec. Wiring F15 to read it would let a workflow pause on a number the owner typed, which is a later change and easy to get wrong if the window differs.

`usage_charges` and `vendor_spend_cents` are not ad spend. The ratios do not read them.

### Table `marketing_spend`

`tenant_id`, `channel`, `campaign` default `''`, `spent_on date`, `amount numeric(14,2)`, `note` default `''`, `origin` check `manual` or `csv`, `external_id` nullable, `created_by`, timestamps, `deleted_at`. Unique `(tenant_id, external_id)` when the external id is set and the row is live. Amount must be greater than or equal to zero. A negative amount is a row error, not a refund model.

Manual entry is `POST /v1/spend`. List is `GET /v1/spend?from=&to=`. Owner and dispatcher only.

### Ratios

`SpendRatios` is pure. Inputs are spend rows and the lead and invoice rows already loaded for the same window.

Join key: `lower(trim(leads.source))` equals `lower(trim(marketing_spend.channel))`. When both campaign fields are non-empty, they must also match the same way. When either campaign is empty, the join is channel only. Unmatched spend still appears, with lead count zero.

| Ratio | Formula |
|---|---|
| Cost per lead | Spend divided by lead count for that join. Null when the lead count is zero. |
| CAC | Spend divided by leads in stage `won` for that join. Null when none are won. Before phase 2, CAC is hidden, not computed from quotes. |
| ROAS | Collected invoice money for contacts of those leads, divided by spend. Collected uses the same revenue formula as section 1. Null when spend is zero. |

Null is the result. The screen shows a dash, not zero and not infinity.

### Phased build

6. Manual rows, the list, and the three ratios next to lead count by source.
7. CSV and XLSX through the importer, target `spend`, origin `csv`, idempotent on `external_id`.

Ad-platform APIs are not a phase of this spec. `AdsPort` stays a name. Adding a credential would be a new environment variable.

### Test plan

- A dispatcher in tenant A does not see tenant B's spend.
- Amount `-1` is rejected.
- Two posts with the same `external_id` leave one row. The second response returns the first id.
- Cost per lead for 100.00 spend and 4 leads with source `web` is 25.00. A lead with source `web_form` is not in that 4.
- CAC is null when those leads are all `new`.
- ROAS uses collected invoice money, not quote totals. A 6800.00 quote and 89.00 collected against 100.00 spend is 0.89, not 68.
- A spend row with channel `web` and campaign `summer-ac` does not join a lead whose campaign is `emergency`.
- Spend import does not write `consent_records` or contacts.
- `usage_charges` is not included in the spend sum.

### May be wrong / trade-offs

Exact text join will show a high CAC for `web` and an unmatched pile for `web_form` until someone renames a source. A synonym table would hide that mistake. The unmatched pile is the point.

CAC as spend over won leads treats every won lead as one acquired customer. Two won leads for one contact double-count. Joining by contact is the alternative and under-counts a real second job. The spec counts leads. The label says leads won, not customers.

ROAS attributed by contact can credit a paid invoice to a source that did not sell that job, once a person has two leads. `quotes.lead_id` does not exist on invoices. Adding `invoices.lead_id` would be more honest and is not in this slice. The ratio is labeled contact-attributed.

F15 still reads whatever the caller put in `spend_cents`. An owner who types 500 there and 500 in this table has not double-spent. They have two unconnected numbers. Connecting them is the easy mistake this spec leaves for later.

Manual-first means the ratios are empty until someone types. That is the smallest spend slice. A blank ratio is a better first screen than a guessed ad-account pull.

## Build order

The phase numbers above are the order. 1 and 2 can ship before 3. 4 cannot ship before 3 is green. 5 needs 4's importer. 6 is independent of import and can follow 2. 7 needs 4 and 6. 8 is out of scope.

## Decisions Arnold still has to make

The consent rule is decided. These are not.

1. Partial commit of a file, or all-or-nothing.
2. Whether a won import row creates an `accepted` quote from `quote_total`, or only stores the amount somewhere else.
3. Whether phone match stays exact digits, knowing a leading `1` will not dedupe.
4. The 2_000_000 byte and 1_000 row caps.
5. Whether XLSX may add one pinned library. CSV does not need it.
6. Whether the local seed grant should keep the demo contact textable (`seed_demo` / `local-only`) or go unknown so the simulator shows the block.
7. Close rate as won over won-plus-lost, which this spec uses, or won over every lead.
8. Whether `/pipeline` stays the job board once `/sales` exists. This spec keeps both.
