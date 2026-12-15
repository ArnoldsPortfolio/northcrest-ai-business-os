# Personal Assistant expansion

Status: proposal. Arnold approves before any of this is built. No product code in the pull request that adds this file.

Parent decision: [ADR 0027](adr/0027-personal-assistant-agent-expansion.md). The assistant today is [ADR 0015](adr/0015-personal-assistant-agent.md). The harness rules are [ADR 0026](adr/0026-agent-harness-placement.md).

## Shared rules

The work stays in `packages/assistant`. The API process constructs the ports. There is no new service.

Each class does one thing. A watcher does not phrase a sentence. A suggestion writer does not send. A habit store does not read mail. Nesting stays at two levels: the feature folder, then the class.

Ports, named when a slice needs them. None of these send in the first slices.

| Port | Role |
|---|---|
| `FleetReadPort` | Already exists. Counts, quotes, invoices, appointments, escalations. No customer phone or email in the prompt. |
| `RunReadPort` | Read harness run status for this tenant: F3, F13, and the other flows. |
| `SuggestionPort` | Insert and list `assistant_suggestions`. |
| `HabitPort` | Insert, list, and delete `assistant_memories`. |
| `ScheduleReadPort` | Appointments and team meetings for this tenant. |
| `MailboxPort` | Later. Mock until an OAuth mailbox exists. |
| `NotifyPort` | In-app first. A later adapter may deliver elsewhere. |

The tenant id comes from the staff session. A body, a model argument, and a mailbox header do not set it. Repositories use `app.tenant_id`. The owner and the dispatcher may read suggestions for that tenant. A dispatcher does not read the owner's habit rows or a mailbox. A technician and a platform admin get no assistant access, as in ADR 0015.

Default autonomy is suggest-only. A click by the owner or dispatcher is required before any later send or booking, and that later action still passes F19 and the verifier. The assistant does not receive a customer send port or a calendar hold.

Cost figures below are not vendor invoices. The repository does not record SignalWire, Resend, or Gmail prices. Token rates in governance default to zero so a price is not invented. The monthly cap defaults to 100.00 until an owner sets another.

## 1. Monitor F3, F13, and workflow runs

**Kind.** Script. Not an agent. Not RAG.

**Data.** `workflow_runs` and `workflow_run_steps` for the session tenant. The fields that matter are status (`escalated`, `dead_letter`, `blocked`, `succeeded`), flow key, and the handoff. F3 and F13 are included because they are harness runs, not because a second model watches them.

**Memory.** None beyond the run row. The prompt is not involved.

**Tenancy.** The writer runs in the request that just finished the harness run, after the session tenant is bound. It does not accept a tenant id argument.

**Autonomy.** It records. It does not text the customer, book, or retry the failed flow. Retry stays F23.

**Cost.** No model call. One extra insert on a bad run.

**Failure modes.** A crashed insert must not fail the customer run. The suggestion write is after the run result is committed, and a failure there is logged as an id, not as the message body. A run the worker would have finished is invisible while staging has no worker. Email-sized polling is not this slice.

**Test plan.** A dead-letter F2 run produces one suggestion and zero mock sends. A succeeded booking produces none. A body tenant id does not attach the suggestion to another company. Two identical runs do not insert two suggestions for the same run id.

### May be wrong / trade-offs

Writing the suggestion in the API request sees only runs the API just executed. A poll every few seconds would see rows written elsewhere and would also wake the API for every tenant. A bus (Redis, SQS, a hosted stream) would see them too and would add a second datastore [ADR 0007](adr/0007-postgres-outbox-no-redis.md) already refused. The trade-off of the in-request write is a blind spot until the existing worker process is running. Starting that process is an Arnold decision. It is not a new service definition.

Watching F3 with another agent would double the voice-minute cost and could book from a summary. The script reads the status the voice run already stored.

## 2. Propose a course of action

**Kind.** Script files the suggestion from the run status and the fleet row. One wording call is allowed only on the daily digest (slice 3 in the ADR), and that call is Ask. It does not choose the action.

**Data.** The suggestion types are a closed list: open escalation, dead letter, invoice balance, quote over the approval threshold, schedule warning from section 6. Dollar amounts are copied from the invoice or quote row. They are not model output.

**Memory.** The suggestion row is the memory. Context window for the digest is the list of those rows, capped. No pgvector.

**Tenancy.** Same session tenant. The dispatcher sees operational suggestions. They do not see habit rows.

**Autonomy.** Suggest-only. Approve and reject are not built yet (ADR 0015). Until those clicks exist, the proposal is a row and a sentence. The click, when it exists, records the staff user. It does not itself send.

**Cost.** Zero until the digest. Then at most one short completion per tenant per local day, and only when `OPENAI_API_KEY` is set. No key means the template "3 invoices open, 1 escalation."

**Failure modes.** A model that adds a number not in the rows is discarded and the template is stored instead. A second proposal for the same subject is not inserted. The legal placeholder is never the suggestion text.

**Test plan.** An invoice balance becomes a suggestion whose amount matches the row. A wording call that mentions a different amount is dropped. No `SmsPort` or `PaymentsPort` method is invoked. Approve is absent, so the test proves the row stays `proposed`.

### May be wrong / trade-offs

Owners may want the assistant to "just send the reminder." That would make it a fourth sender beside F2, F11, and F19. The trade-off of suggest-only is a slower collection on the day nobody opens the desk. The trade-off of autonomy is a reminder that skips consent. Keep the click.

One wording call per day can sound thin. A call per event will burn the cap on a noisy tenant and will invent color the counts do not support. The charter already forbids commentary the numbers do not support, on the digest in F21. The same rule applies here.

## 3. Learn from the owner and the dispatcher

**Kind.** Script. Not an agent. Not RAG. A habit is a count, not a paragraph the model remembers.

**Data.** Clicks, once approve and reject exist: which suggestion type was accepted, the hour in the tenant's timezone, and the staff user id. No customer message body. No mailbox.

**Memory.** Structured rows in `assistant_memories`. The table already exists and the learning loop does not. Each row stores the preference key, the staff user, the evidence count, the last-seen time, and a source of `observed`. Pgvector is the wrong store. It cannot be listed row by row or deleted as one fact. The context window receives at most five confirmed preferences, and only after the evidence count reaches three.

**Tenancy.** Habits are per staff user inside the session tenant. The owner sees and deletes their own. The owner may also wipe the tenant's assistant memories. A dispatcher does not read the owner's habits. Erase is a delete of those rows, plus a refusal to put them back from a transcript.

**Autonomy.** A habit changes sort order of suggestions. It never flips a step to auto-send or auto-book.

**Cost.** No model call. A handful of rows per user.

**Failure modes.** A single click is not a habit. Fewer than three accepts leaves the row `unconfirmed` and out of the prompt. Erase removes the row in the same request. A transcript is not replayed to rebuild it. The assistant does not store health, family, or financial traits. That rule is already in [MEMORY_AND_CONTEXT.md](agents/MEMORY_AND_CONTEXT.md).

**Test plan.** Two accepts do not enter the prompt. The third does. Delete removes it and the next turn's prompt does not contain it. A dispatcher token cannot read the owner's habit. A habit row cannot set `autonomy` to `auto`.

### May be wrong / trade-offs

Learning from "what they usually do" drifts. A owner who once approved morning jobs will keep seeing morning jobs after the season changes. The evidence count and a 90-day last-seen limit are the brake. The trade-off is a colder assistant that forgets a real preference. That is the better failure.

It also gets creepy if the row is a story ("you always sound rushed on Mondays") instead of a key (`prefers_digest_at_18:00`). Store the key. The desk must show the key, the count, and a delete control before this slice is done. Hiding learning inside a vector index would make erase a guess.

## 4. Alert the owner and the dispatcher

**Kind.** Script. The digest wording, if any, is the one call from section 2.

**Data.** Suggestion rows newer than the last digest, plus the quiet-hours window already configured for the tenant (default 21:00–08:00 local, [ADR 0014](adr/0014-accepted-safe-defaults.md)).

**Memory.** A `last_notified_at` on the staff user or on the suggestion. Not a vector.

**Tenancy.** The notifier loads the session tenant's open suggestions. It does not take a phone number from the model.

**Autonomy.** In-app is not a send to a customer. A later SMS or email to the owner is still a staff notification, and it stays mocked until Arnold picks a vendor and supplies a key outside git. It is not autonomous toward customers.

**Cost.** In-app: none. Web push: a browser permission and a push service this repo does not have. SMS: a per-message vendor price that is not in the repo. Email: the same. Do not invent those prices.

**Failure modes.** More than five new suggestions in an hour collapse into one digest line. Quiet hours hold everything except an F22 emergency and a same-day schedule clash from section 6. A failed later delivery becomes an in-app row, not a retry storm. The body of a customer message is not in the push text.

**Test plan.** Six ordinary suggestions in an hour become one digest. An emergency inside quiet hours still produces one in-app row. A non-emergency inside quiet hours waits. The mock SMS and mock email ports are not called in this slice.

### May be wrong / trade-offs

**Polling versus a bus** is settled in section 1 for workflow runs. Notifications are the same rows. A push channel does not require a bus.

**Which channel.** The desk is the channel that already exists. Web push needs a service worker and a vendor or a browser quota, and the owner can deny permission. SMS via SignalWire adds a vendor [ADR 0003](adr/0003-ports-and-mock-telephony.md) did not name (that port is shaped for Twilio or Telnyx) and a per-message cost on top of customer SMS. Email via Resend is a new provider beside the mock `EmailPort`. Either outside channel can fire while the owner is with a customer. The trade-off of in-app only is a missed alert when the desk is closed. That is acceptable until Arnold says the missed alert costs more than the noise. If he wants one outside ping, the recommendation is a mocked email to the owner's own address for emergencies only, still not Resend and still not SignalWire, until he names the vendor.

**Fatigue.** A ping per run will train the owner to ignore F22. The cap and the digest are the product. The trade-off is a delayed notice on a non-urgent balance. Urgent stays immediate and in-app.

## 5. Team email and messages, and suggested calendar events

**Kind.** Off in the first slices. When Arnold turns it on: retrieval of the connected mailbox (one folder he named) plus one draft of a calendar suggestion. Not an agent loop. Not GraphRAG. Customer threads are not this capability.

**Data.** A mailbox connection stored as a tenant secret reference in the host environment, not in git. The messages that may be read are the ones in the folder the owner selected. Team-member chat inside this product, if it is only staff-to-staff desk notes, can be a later `MessagePort` filtered to staff authors. Personal SMS of a technician is out of scope.

**Memory.** The draft event is a suggestion row: title, start, end, source message id. The message body is not copied into `assistant_memories`. Pgvector is not required for a folder that is small enough to list. If a mailbox is large, search is the provider's query first. A vector index of staff mail is a later ADR, not this one.

**Tenancy.** The connection belongs to the session tenant and to the staff user who completed OAuth. A dispatcher does not read the owner's mailbox. Another tenant's mail is unreachable because the token is loaded after `app.tenant_id` is set, and the token row's tenant must match.

**Autonomy.** Suggest a calendar event. Do not insert it into `appointments` or `team_meetings`. The owner clicks to create it, and the create still goes through the schedule guard in section 6.

**Cost.** No Gmail or Outlook call while the port is the mock. A real connection costs Arnold's time for vendor app verification (Google's OAuth verification or Microsoft's publisher verification). That time is not estimated here as a calendar. API fees for those vendors are not in the repo.

**Failure modes.** No token: the capability stays off and the desk says so. A token for the wrong account: the read returns nothing and logs the staff user id, not the message. A suggested event that overlaps a job is filed as a warning, not as an insert. The mock mailbox returns fixture messages only in tests, with fictional people.

**Test plan.** With the mock, a fixture "team standup Tuesday 9" becomes a suggestion and not an appointment row. A second tenant's fixture is not returned. A dispatcher session does not receive mailbox text. Overlap with a booked appointment marks the suggestion `conflict` and still does not insert.

### May be wrong / trade-offs

Reading staff mail is the privacy risk in this proposal. Consent has to be specific: which user, which provider, which folder, and a visible disconnect that deletes the token reference. A blanket "monitor the team" will pull in personal mail, HR notes, and customer threads that belong to F19. The trade-off of staying off is that the assistant cannot turn "let's meet at 3" into a suggested event. That is the right default until Arnold accepts the consent screen.

Gmail is still a mock. Switching the mock to live Gmail or Outlook is not a code default. It needs the OAuth app, the verification wait, and a secret that never enters git. Starting that work inside the first money slice would block the invoice suggestion on a vendor review.

## 6. Constraints and mis-scheduling

**Kind.** Script. The exclusion constraint remains the authority for two overlapping appointments. This script reads what the constraint does not cover.

**Data.** `appointments` for one technician and one day. `team_meetings` for the same window. A drive gap is a tenant setting, default 30 minutes, marked as an assumption because no measured drive time exists in the repo. Job count for overload is a tenant setting, default 6, also an assumption.

**Memory.** None. The warning is a suggestion row that cites appointment ids and meeting ids.

**Tenancy.** Session tenant only. A technician id in the body does not switch tenants. The query uses the session setting.

**Autonomy.** Suggest-only. The script does not move, cancel, or hold.

**Cost.** No model call. A few queries per day per tenant, or one query at the end of a booking run.

**Failure modes.** Two appointments that overlap never get here, because the database already rejects the second hold. A meeting on top of a job does get here, because `team_meetings` has no exclusion against `appointments`. A warning with a stale clock is rebuilt from the rows, not from the previous suggestion text. Missing coordinates: do not invent a drive time. Use the configured gap only.

**Test plan.** Two overlapping appointment inserts: the second fails in the database, and the assistant is not required to catch it. A team meeting inside a booked appointment creates one suggestion and does not change either row. Six jobs then a seventh creates an overload suggestion. A 20-minute gap with a 30-minute setting creates a travel suggestion. A body tenant id is ignored.

### May be wrong / trade-offs

The 30-minute gap and the six-job cap will be wrong for some companies. They are assumptions, not data. A rural tenant will get false travel warnings. A plumbing company with short stops will get false overload warnings. Both numbers have to be tenant settings the owner can change, or the suggestions will be ignored.

Calling this "double-booking detection" would be wrong. The database already does that for appointments. The assistant's value is the meeting clash and the drive gap. Over-claiming double-booking will hide the constraint that already works.

## 7. MCP servers

**Kind.** Not an agent. A read-only HTTP surface on the API, same session rule, same tenant setting. The assistant does not become an MCP client in the first MCP slice.

**Data.** Fleet counts, open suggestions, and today's appointments. The same reads as `FleetReadPort` and `ScheduleReadPort`. No message bodies.

**Memory.** None on the MCP call. It returns current rows.

**Tenancy.** The caller is the staff session, or a later token minted from that session. A token cannot name another tenant. Customer send, pay, and hold are not tools on this surface.

**Autonomy.** Read-only. If Claude or ChatGPT asks the tool to "text the customer," the tool refuses and points at the suggestion list.

**Cost.** No extra host if it is a route on the API. No model call inside the tool. The owner's outside assistant spends that owner's own account, which is not this product's bill. That split should be said in the tool description so it is not a surprise.

**Failure modes.** A missing session is 401. A technician is 403. A write-shaped tool name is 404. The response omits phone, email, and message body. Rate limit uses the existing tenant rate window so one outside client cannot read the fleet in a loop.

**Test plan.** An owner session lists counts for that tenant only. A second tenant's invoice is absent. A tool named `send_sms` is refused. The response JSON has no phone field.

### May be wrong / trade-offs

Three shapes:

- **A.** The Personal Assistant consumes outside MCP servers (calendar, mail, QuickBooks, Jobber, or others). That pulls data in. It also adds one OAuth app per vendor and a second path beside `CalendarPort` and `PaymentsPort`.
- **B.** This product exposes a read-only MCP server so an owner's Claude or ChatGPT can call the fleet and the suggestions.
- **C.** Both.

Recommend **B first**, and only the reads listed above. The assistant's own suggestions do not need an outside server to exist. Option A is how the mailbox and a real accounting link would arrive later, and only for a product Arnold names. Option C doubles the surface before either side has a test. The trade-off of B-only is that the desk assistant cannot see QuickBooks until A exists. The trade-off of A-first is a vendor project that blocks the invoice suggestion.

**Most used tools.** There is no usage table for outside products in this repository. Do not treat QuickBooks or Jobber as measured winners. The assumption, from the workflow map only, is that the owner's day is the dispatch board, the open invoices, and the escalations. Those are the reads option B should expose. If Arnold's companies live in a different product, he should name it. That name replaces the assumption. It is not something this spec can discover.

The ux-roadmap already lists MCP as a later palette group on the workflow canvas. That palette is not this server. Mixing them would make a canvas node the same thing as an outside client's token.

## What this spec will not do

- It will not add a Railway service, an environment variable, an auth change, a billing change, or a Neon change.
- It will not send SMS, email, or a calendar write for real.
- It will not turn Gmail from a mock into a live client.
- It will not put the assistant on the voice gateway.
- It will not let a habit or a mailbox draft skip the human click.
