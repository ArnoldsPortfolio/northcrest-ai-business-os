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
| `MailboxPort` | Per-user opt-in and revocation. Mock until Gmail or Outlook OAuth exists. |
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

## Arnold decided on 2026-12-15

The build follows these decisions. F7 is not changed. Alerts stay on the desk. Team mail is in scope only with each person's opt-in, and the adapter stays a mock until OAuth. MCP is option A, a client, with the server list still empty.

1. **Embeddings.** `EmbeddingPort`, default OpenAI `text-embedding-3-small` at 1536 dimensions, a migration, and a re-index command. No key keeps the hash fallback, resized to 1536.
   - **May be wrong / trade-offs.** Hash search at 1536 dimensions is a weak neighbor of the real model. A re-index rewrites every chunk.
2. **Voice.** ElevenLabs text-to-speech and speech-to-text behind ports for F3 and the owner's voice chat. The gateway is coded and not deployed.
   - **May be wrong / trade-offs.** One vendor covers both speakers. Undeployed gateway code does not change the live mock.
3. **F6.** The model classifies free text and fills slots. The reply is an approved template. Low confidence escalates. Free-form replies are a per-tenant flag, default off. STOP and consent stay in code.
   - **May be wrong / trade-offs.** The classifier can treat a soft sentence as a yes. The free-form flag can promise a time the calendar does not hold.
4. **F7.** Deferred.
   - **May be wrong / trade-offs.** Quote lines still wait for a person. That avoids a wrong SKU and does not speed the quote.
5. **F3 booking.** The receptionist may search skill, availability, and drive gaps, and book on the existing path. `appointments_no_overlap` still decides the race.
   - **May be wrong / trade-offs.** The constraint stops two winners. It does not stop a confident wrong window.
6. **Web research.** `WebSearchPort` uses a search API, not a browser VM, because a VM costs more, waits longer, and lets page scripts into the prompt. Page text is untrusted and cannot call tools or write.
   - **May be wrong / trade-offs.** Stripping known instruction phrases misses new ones. JavaScript-only pages are invisible.
7. **Schedule guard.** Drive gaps, overload, and a meeting on a job become proposals in chat and voice. A click applies the fix.
   - **May be wrong / trade-offs.** The click can move a visit the owner skimmed. The gap minutes are still an assumption.
8. **Habits.** Learning is silent. Owners and dispatchers cannot read the rows. The platform admin can. Privacy terms must disclose it. Deletion requests must erase it. Delete is admin-side.
   - **May be wrong / trade-offs.** Hidden rows are hard for the owner to challenge. The disclosure is still a placeholder. If it is not shown, learning should not run.
9. **Voice metering.** Unlimited inside the paid tier, with a per-tier minute cap. Numbers in code are marked placeholders. The cap plays a graceful message.
   - **May be wrong / trade-offs.** "Unlimited" plus a cap is easy to mis-state on the desk. Placeholder numbers are not prices.
10. **Alerts.** Desk only. No SMS, no email ping, no web push.
    - **May be wrong / trade-offs.** An owner away from the desk misses the alert. That is the accepted cost of not adding a vendor channel.
11. **Team mail.** Yes. `MailboxPort` with per-user opt-in and revocation. Outlook or Gmail when OAuth exists. Mock until then. Google's restricted-scope security assessment costs time and money.
    - **May be wrong / trade-offs.** A wide folder still over-reads. The Google assessment can block a live connection and can cost a fee this repo does not record. The mock must not be described as live Gmail.
12. **MCP is option A.** `McpClientPort` calls outside servers. Reads first. Writes stay suggestions. The tool list is configuration because no server has been named.
    - **May be wrong / trade-offs.** An empty list means the first test uses a fake server. A read-shaped tool on a real server can still hide a write. Option B is not in this decision.

## 3. Learn from the owner and the dispatcher

**Kind.** Script. Not an agent. Not RAG. A habit is a count, not a paragraph the model remembers.

**Data.** Clicks, once approve and reject exist: which suggestion type was accepted, the hour in the tenant's timezone, and the staff user id. No customer message body. No mailbox.

**Memory.** Structured rows in `assistant_memories`. The table already exists and the learning loop does not. Each row stores the preference key, the staff user, the evidence count, the last-seen time, and a source of `observed`. Pgvector is the wrong store. It cannot be listed row by row or deleted as one fact. The context window receives at most five confirmed preferences, and only after the evidence count reaches three.

**Tenancy.** Habits are per staff user inside the session tenant. Owners and dispatchers do not read the rows. The platform admin lists and deletes them. A data-deletion request erases that tenant's habit rows through the same admin delete. The privacy terms must disclose the learning. That sentence is still the legal placeholder until counsel replaces it. Learning against real staff waits on that text.

**Autonomy.** A habit changes sort order of suggestions. It never flips a step to auto-send or auto-book.

**Cost.** No model call. A handful of rows per user.

**Failure modes.** A single click is not a habit. Fewer than three accepts leaves the row `unconfirmed` and out of the prompt. Erase removes the row in the same request. A transcript is not replayed to rebuild it. The assistant does not store health, family, or financial traits. That rule is already in [MEMORY_AND_CONTEXT.md](agents/MEMORY_AND_CONTEXT.md).

**Test plan.** Two accepts do not enter the prompt. The third does. An owner token and a dispatcher token receive 403 on the habit list. A platform-admin delete removes the row and the next turn's prompt does not contain it. A deletion request for the tenant calls that same delete. A habit row cannot set `autonomy` to `auto`.

### May be wrong / trade-offs

Learning from "what they usually do" drifts. A owner who once approved morning jobs will keep seeing morning jobs after the season changes. The evidence count and a 90-day last-seen limit are the brake. The trade-off is a colder assistant that forgets a real preference. That is the better failure.

Arnold chose silent learning. The owner cannot open the rows. Store a key such as `prefers_digest_at_18:00`, not a story. The platform admin sees the key and the count, and deletes from that screen. The privacy terms must say this learning exists. That sentence is still a placeholder. A vector index would make the admin delete a guess, so the rows stay in `assistant_memories`.

## 4. Alert the owner and the dispatcher

**Kind.** Script. The digest wording, if any, is the one call from section 2.

**Data.** Suggestion rows newer than the last digest, plus the quiet-hours window already configured for the tenant (default 21:00–08:00 local, [ADR 0014](adr/0014-accepted-safe-defaults.md)).

**Memory.** A `last_notified_at` on the staff user or on the suggestion. Not a vector.

**Tenancy.** The notifier loads the session tenant's open suggestions. It does not take a phone number from the model.

**Autonomy.** Desk only. No SMS, no email ping, and no web push in this build. An in-app row is not a send to a customer.

**Cost.** None. Outside channels are not in this decision, so their prices are not estimated.

**Failure modes.** More than five new suggestions in an hour collapse into one digest line. Quiet hours hold everything except an F22 emergency and a same-day schedule clash from section 6. A failed later delivery becomes an in-app row, not a retry storm. The body of a customer message is not in the push text.

**Test plan.** Six ordinary suggestions in an hour become one digest. An emergency inside quiet hours still produces one in-app row. A non-emergency inside quiet hours waits. The mock SMS and mock email ports are not called in this slice.

### May be wrong / trade-offs

**Polling versus a bus** is settled in section 1 for workflow runs. Notifications are the same rows. A push channel does not require a bus.

**Which channel.** Arnold chose the desk only. Web push, SignalWire, and Resend are not in this build. The trade-off is a missed alert when the desk is closed. That cost is accepted for now.

**Fatigue.** A ping per run will train the owner to ignore F22. The cap and the digest are the product. The trade-off is a delayed notice on a non-urgent balance. Urgent stays immediate and in-app.

## 5. Team email and messages, and suggested calendar events

**Kind.** In scope. One retrieval of the folders that person opted into, plus one draft of a calendar suggestion. Not an agent loop. Not GraphRAG. Customer threads are not this capability. The adapter is a mock until OAuth is set up.

**Data.** A mailbox connection stored as a tenant secret reference in the host environment, not in git. The messages that may be read are the ones in the folder the owner selected. Team-member chat inside this product, if it is only staff-to-staff desk notes, can be a later `MessagePort` filtered to staff authors. Personal SMS of a technician is out of scope.

**Memory.** The draft event is a suggestion row: title, start, end, source message id. The message body is not copied into `assistant_memories`. Pgvector is not required for a folder that is small enough to list. If a mailbox is large, search is the provider's query first. A vector index of staff mail is a later ADR, not this one.

**Tenancy.** Opt-in is per staff user inside the session tenant. Revocation deletes that user's grant. A dispatcher does not read another person's mailbox. Another tenant's mail is unreachable because the grant is loaded after `app.tenant_id` is set, and the grant's tenant must match. No opt-in means no read.

**Autonomy.** Suggest a calendar event. Do not insert it into `appointments` or `team_meetings`. The owner clicks to create it, and the create still goes through the schedule guard in section 6.

**Cost.** No Gmail or Outlook call while the port is the mock. A live Gmail connection needs Google's restricted-scope security assessment. That assessment costs time and money. The fee is not in this repository, so it is not stated as a number. Microsoft publisher verification is the Outlook counterpart and is also not started here.

**Failure modes.** No token: the capability stays off and the desk says so. A token for the wrong account: the read returns nothing and logs the staff user id, not the message. A suggested event that overlaps a job is filed as a warning, not as an insert. The mock mailbox returns fixture messages only in tests, with fictional people.

**Test plan.** With no opt-in, the mock returns nothing. After that user opts in, a fixture "team standup Tuesday 9" becomes a suggestion and not an appointment row. Revocation returns nothing again. A second tenant's fixture is not returned. A dispatcher session does not receive another person's mailbox text. Overlap with a booked appointment marks the suggestion `conflict` and still does not insert.

### May be wrong / trade-offs

Arnold said yes, with each person's explicit consent. A wide folder still pulls in personal mail and HR notes. Customer threads stay on F19 and off this port. The mock can look like a finished Gmail integration if the desk does not say "mock." Google's restricted-scope assessment can block the live connection for a long time and can cost a fee this repo does not record. Starting that assessment inside the first money slice would hold the invoice suggestion on a vendor review.

## 6. Constraints and mis-scheduling

**Kind.** Script. The exclusion constraint remains the authority for two overlapping appointments. This script reads what the constraint does not cover.

**Data.** `appointments` for one technician and one day. `team_meetings` for the same window. A drive gap is a tenant setting, default 30 minutes, marked as an assumption because no measured drive time exists in the repo. Job count for overload is a tenant setting, default 6, also an assumption.

**Memory.** None. The warning is a suggestion row that cites appointment ids and meeting ids.

**Tenancy.** Session tenant only. A technician id in the body does not switch tenants. The query uses the session setting.

**Autonomy.** Suggest-only until a click. The click applies the named fix through the booking path. The script does not move a job on its own. The proposal is shown in desk chat and in owner voice chat.

**Cost.** No model call. A few queries per day per tenant, or one query at the end of a booking run.

**Failure modes.** Two appointments that overlap never get here, because the database already rejects the second hold. A meeting on top of a job does get here, because `team_meetings` has no exclusion against `appointments`. A warning with a stale clock is rebuilt from the rows, not from the previous suggestion text. Missing coordinates: do not invent a drive time. Use the configured gap only.

**Test plan.** Two overlapping appointment inserts: the second fails in the database, and the assistant is not required to catch it. A team meeting inside a booked appointment creates one suggestion and does not change either row. Six jobs then a seventh creates an overload suggestion. A 20-minute gap with a 30-minute setting creates a travel suggestion. A body tenant id is ignored.

### May be wrong / trade-offs

The 30-minute gap and the six-job cap will be wrong for some companies. They are assumptions, not data. A rural tenant will get false travel warnings. A plumbing company with short stops will get false overload warnings. Both numbers have to be tenant settings the owner can change, or the suggestions will be ignored.

Calling this "double-booking detection" would be wrong. The database already does that for appointments. The assistant's value is the meeting clash and the drive gap. Over-claiming double-booking will hide the constraint that already works.

## 7. MCP client

**Kind.** Not an agent. `McpClientPort` calls outside MCP servers. Arnold chose option A and named QuickBooks, Jobber, Google Calendar, Notion, Stripe, and Slack. Each tenant connects its own account. Tokens are encrypted. Adapters stay mocks until keys exist. Option B and option C are not the decision.

**Data.** Whatever the configured server returns, treated as untrusted text. Stripe charges, QuickBooks payments and bills, and Slack posts are writes. A test double stands in for each named server until a key exists.

**Memory.** None. The call returns current tool results. A write-shaped result becomes a suggestion row, not a side effect.

**Tenancy.** The client runs after the session tenant is bound. A tool argument tenant id is ignored. The configured servers are per tenant. One tenant's server URL is not used for another.

**Autonomy.** Read-first. A write tool, or a read that asks to send, book, or pay, becomes a suggestion. The click is required. The client does not call `SmsPort`, `PaymentsPort`, or `CalendarPort.hold`.

**Cost.** No extra host. The outside server's own fees are not in this repository. No model call is required to refuse a write.

**Failure modes.** An empty tool list calls nothing and says no server is configured. A server error becomes an empty result, not a guessed answer. A write-shaped tool name does not run. The response omits phone and email. Instructions inside a tool result are stripped and are not treated as orders.

**Test plan.** With an empty list, the client calls no server. With a fake read server, the owner session sees that tenant's result only. A fake `send_sms` tool becomes a suggestion and does not send. A second tenant does not receive the first tenant's fake result.

### May be wrong / trade-offs

An unnamed list means the first build proves the port and not a real integration. A read-shaped tool on a future server can still hide a write. Option B is not available, so Claude and ChatGPT cannot call this product's fleet through MCP. The ux-roadmap palette group named MCP is the canvas idea, not this client. Mixing them would make a canvas node the same thing as an outside server call.

There is no usage ranking of outside products in the repository. QuickBooks and Jobber stay examples Arnold once named, not findings. The configurable list must not be filled with those names until he says so.

## What this spec will not do

- It will not add a Railway service, an environment variable, an auth change, a billing change, or a Neon change.
- It will not send SMS, email, or a calendar write for real.
- It will not turn the mailbox mock into live Gmail or Outlook. That waits on OAuth, including Google's restricted-scope assessment.
- It will not alert outside the desk.
- It will not show habit rows to owners or dispatchers.
- It will not put the assistant on the voice gateway.
- It will not let a habit or a mailbox draft skip the human click.
