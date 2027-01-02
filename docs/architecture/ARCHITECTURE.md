# North Crest AI Business OS — architecture

Status: **proposed design, waiting for Arnold Morales to review.** Nothing is deployed.

The Personal Assistant Agent is in the product. See [ADR 0015](../adr/0015-personal-assistant-agent.md) and [ADR 0016](../adr/0016-assistant-elevenlabs-voice.md). Every agent follows the shared policy in [ADR 0019](../adr/0019-agent-self-governance.md). It is a desk chat for the owner and dispatcher. It is not one of F1–F23. Spoken replies use ElevenLabs when a key is set, and the browser's speech synthesis when it is not. The owner can ask it to add a contact, schedule a meeting, create a task or send an email. It only proposes these; each runs after the owner taps Confirm (see "Owner-confirmed actions"). Memory learning and the event-driven suggestion worker are later phases.

This document is the design he can read from top to bottom. Decisions that would be expensive to undo are ADRs in [docs/adr](../adr). How agents behave is in [docs/agents](../agents/README.md). The requirements record is [docs/BUSINESS_REQUIREMENTS_RECORD.md](../BUSINESS_REQUIREMENTS_RECORD.md). Proposed product requirements that are not in that record yet start with [Agent personas and avatars](../requirements/agent-personas-and-avatars.md).

The repository execution map (`MERMAID.md`) is not in this pull request on purpose. That map has to be traced from real files. Writing it now would invent paths. The prompt that will generate it lives at [MERMAID_ARCHITECTURE_PROMPT.md](../../MERMAID_ARCHITECTURE_PROMPT.md). `AGENTS.md` says to add the map in the same change as the code.

## 1. System overview and goals

North Crest Ventures sells a multi-tenant "business in a box" to home-services companies. The software answers the phone and the web lead, qualifies the job, books a technician, prices a quote from the company's own catalog, takes a deposit, runs the job, collects the invoice, asks for a review, and keeps the back office moving. Staff stay in control of money, safety, and anything the agent is not allowed to decide.

A successful v1, about two weeks after this design is approved, is a polished core:

- The 23 P0 capabilities work against mock adapters, with no paid vendor keys.
- Flows F1 through F14 run end to end on those mocks.
- The staff UI covers the owner desk: dashboard, live inbox, pipeline, dispatch, invoices, reviews, agent activity and escalations, onboarding, and settings.
- A second tenant with the same phone numbers cannot read the first tenant's rows.

The design still covers F15–F23, the phase-2 campaign and HR agents, and the P1 features, so the core does not block them. The first build does not try to finish every later flow before the core is solid.

The product keeps its own database. It does not read or write any other CRM.

### What "good" looks like in the design

- One modular monolith, plus a thin voice process that never touches the database.
- Tenant id comes from the staff session or from a trusted channel fact. Isolation is enforced in Postgres.
- Agents call ports. Mocks implement the ports. Telephony and SMS are mock-only in v1, shaped so SignalWire or Telnyx can be added later.
- Prices, scores, consent, and double-booking rules live in domain code. A model may draft words. It does not get to invent a price or pick a tenant.
- Legal sentences for consent, recording, quiet hours, fees, and deletion are placeholders until Arnold or his counsel supplies them.

## 2. Requirements summary

Confirmed by Arnold on 2026-12-12. The full record is [docs/BUSINESS_REQUIREMENTS_RECORD.md](../BUSINESS_REQUIREMENTS_RECORD.md).

| Topic | Confirmed answer |
|---|---|
| Goal | Multi-tenant SaaS. Agents run the home-services journey and the back office. |
| People | Caller, owner, dispatcher, technician, North Crest platform admin. |
| Workflows | F1–F23 were confirmed on 2026-12-12. The node canvas for them was cancelled on 2026-12-15. |
| Must-have | 23 P0 features. P1 and P2 can wait. |
| First slice | P0, F1–F14 end to end, full UI, plus the consent, escalation, and error gates those flows already use. |
| Phone and SMS | Mock. Port shaped for SignalWire or Telnyx later. No real vendor adapter now. |
| Other vendors | OpenAI, calendar, Stripe, and email behind ports. Mocks for local development. |
| Data | Customer personal data, recordings when enabled, payment references. No raw card numbers. |
| Legal text | Not written. Placeholders only. |
| Scale | 100 or more tenants in v1. |
| Uptime | 24/7 answering is expected. Formal SLA not set. |
| Budget and hosts | About $100–$300 a month. Vercel, Railway, Neon. Do not deploy in this work. |
| Timeline | Usable v1 in about two weeks after design approval. Core over breadth. |
| Metrics | Calls answered, missed calls, speed-to-lead, jobs booked, quotes, collections, response time. Targets not set. |
| Maintainer | Arnold Morales, with coding agents. |

Coding rules he set: object-oriented design, idiomatic Python and TypeScript, one responsibility per function, high modularity, low coupling, explicit ports, about two levels of nesting, tenant id from the session only, no secrets in git.

## 3. C4 level 1 — system context

The system is one product. People and outside systems sit around it. Databases, processes, and classes are not on this diagram.

```mermaid
C4Context
    title Level 1 System Context — North Crest AI Business OS

    Person(caller, "Caller or customer", "Phones, texts, or sends a web lead")
    Person(owner, "Business owner", "Approves quotes, sets policy, reads the digest, chats with the Personal Assistant Agent")
    Person(dispatcher, "Dispatcher", "Works the inbox, pipeline, and dispatch board")
    Person(technician, "Technician", "Runs the assigned job")
    Person(admin, "North Crest platform admin", "Onboards a tenant and checks isolation")

    System(os, "North Crest AI Business OS", "Runs the customer journey and back office for many home-services companies")

    System_Ext(phone, "Telephony and SMS", "Mocked in v1. Port shaped for SignalWire or Telnyx later")
    System_Ext(openai, "OpenAI", "Realtime voice and optional drafting. Mocked when no key is set")
    System_Ext(calendar, "Calendar", "Mocked in v1. Port shaped for Google Calendar or Cal.com later")
    System_Ext(stripe, "Stripe", "Invoice pay links and product subscriptions")
    System_Ext(email, "Email provider", "Mocked in v1")
    System_Ext(elevenlabs, "ElevenLabs", "Spoken replies for the desk and the phone receptionist when a key is set")

    Rel(caller, phone, "Calls and texts")
    Rel(phone, os, "Inbound call, SMS, delivery status")
    Rel(os, phone, "Replies, reminders, transfers")
    Rel(owner, os, "Signs up, approves, configures, reads reports")
    Rel(dispatcher, os, "Dispatches and handles escalations")
    Rel(technician, os, "Updates the job")
    Rel(admin, os, "Onboards a tenant")
    Rel(os, openai, "Personal Assistant Agent model calls when a key is set")
    Rel(os, calendar, "Holds and bookings")
    Rel(os, stripe, "Invoice pay links, subscription checkout, billing portal, and webhooks")
    Rel(os, email, "Mail when SMS is not allowed")
    Rel(os, elevenlabs, "Text to speech for an assistant reply and the phone receptionist")
```

Checklist: the system is one box; every person in the requirements is on the diagram; every external system Arnold named is on the diagram; each line says what moves; no databases or classes appear here.

## 4. C4 level 2 — containers

One deployable UI, one API process that contains the brain, one worker, one voice gateway, and one database. That is the modular monolith from [ADR 0001](../adr/0001-modular-monolith.md) and the hosts from [ADR 0009](../adr/0009-hosting-targets-not-deployed.md).

```mermaid
C4Container
    title Level 2 Containers — North Crest AI Business OS

    Person(caller, "Caller or customer", "Phones or texts")
    Person(staff, "Staff", "Owner, dispatcher, technician, or platform admin")

    System_Boundary(os, "North Crest AI Business OS") {
        Container(web, "Staff desk", "Next.js on Vercel", "Dashboard, inbox, pipeline, dispatch, money, reviews, agents, Personal Assistant Agent, onboarding, settings, public pricing")
        Container(voice, "Voice gateway", "TypeScript on Railway", "Chat-supervisor realtime session. Speaks and listens. Delegates decisions. No database")
        Container(api, "API and brain", "Python FastAPI and LangGraph on Railway", "Sessions, webhooks, supervisor, flows F1 to F23, ports, platform observability")
        Container(worker, "Worker", "Python on Railway", "Outbox delivery, briefings, appointment reminders, webhook checks, chases, dead-letter")
        ContainerDb(db, "Primary database", "Neon Postgres", "Tenants, journey data, outbox, events, checkpoints, row-level security")
    }

    System_Ext(phone, "Telephony and SMS mock", "Simulated calls and texts in v1")
    System_Ext(openai, "OpenAI", "Used only when a key is configured")
    System_Ext(vendors, "Calendar, Stripe, email", "Mock adapters in v1")
    System_Ext(elevenlabs, "ElevenLabs", "Streaming text-to-speech when ELEVENLABS_API_KEY is set")

    Rel(staff, web, "Uses in the browser")
    Rel(web, api, "HTTPS JSON, staff session cookie")
    Rel(web, api, "Assistant speech audio, session cookie")
    Rel(caller, phone, "Calls or texts")
    Rel(phone, voice, "Audio and inbound SMS events")
    Rel(voice, phone, "Speech, gather, transfer, SMS send")
    Rel(voice, api, "HTTPS delegate request and result")
    Rel(api, db, "SQL in a transaction with tenant set")
    Rel(worker, db, "Claims outbox and scheduled work")
    Rel(api, openai, "Personal Assistant Agent model calls when OPENAI_API_KEY is set")
    Rel(api, elevenlabs, "POST text-to-speech for a desk reply or a phone prompt")
    Rel(phone, api, "SignalWire voice webhooks and signed Play audio")
    Rel(voice, openai, "Optional realtime session")
    Rel(worker, vendors, "Delivers through ports")
    Rel(api, vendors, "Reads availability and prices through ports")
```

The voice gateway is its own process because it is TypeScript and because it is forbidden to hold a database URL. The API and the worker share Python packages. They are two processes so a slow reminder run does not block a phone turn. Teammate SMS fallback uses the SignalWire adapter inside the API. Inbound texts, including a field tech's reply, hit `POST /v1/webhooks/signalwire/sms` on the API. Inbound phone calls hit `POST /v1/webhooks/signalwire/voice` on the API. Spoken prompts use ElevenLabs from that process when `ELEVENLABS_API_KEY` is set, and SignalWire `<Say>` when it is not.

A visitor opens `/pricing` with no session. The page is static. Its buttons link to `/signup` and `/get-started`. It does not call the API and it does not sit inside the desk shell, so an anonymous visit is not sent to sign-in.

There is no Redis. Queues are tables. See [ADR 0007](../adr/0007-postgres-outbox-no-redis.md).

The API healthcheck path is `GET /health`. The desk healthcheck path is `GET /api/health`. Both return `{ok, version}` and neither requires a session. The staff desk proxy forwards only `/health` and `/v1/*` under `/api/backend`. Public links on `PUBLIC_BASE_URL` (`/v1/f/*`, `/v1/pay/*`, `/v1/unsubscribe/*`, `/v1/webhooks/*`, `/v1/sms-policy/*`, the mail OAuth callbacks `/v1/mail/gmail/callback` and `/v1/mail/outlook/callback`, the connector OAuth callbacks `/v1/connections/{hubspot,salesforce,jobber,quickbooks}/callback`, and `/v1/bank-feed/callback`) are forwarded by `apps/admin-web/app/v1/[...path]/route.ts` to the API, keeping the original path, query string, raw body, and signature headers such as `X-SignalWire-Signature`. Staff mail, connection, and bank-feed routes stay on `/api/backend`.

## 5. C4 level 3 — components inside the API and brain

Dependencies point downward: HTTP, then the journey runner, then domain services and ports, then repositories. Adapters sit at the edge and are passed in. Graph code does not construct them.

```mermaid
C4Component
    title Level 3 Components — API and brain

    Container_Boundary(api, "API and brain") {
        Component(routes, "HTTP routes", "FastAPI", "Auth, validation, mapping. No SQL and no flow rules")
        Component(session, "Staff session", "Module", "Cookie, password check, role")
        Component(tenancy, "Tenancy", "Module", "The only place that sets app.tenant_id")
        Component(hooks, "Webhook verification", "Module", "Signature, timestamp, key lookup")
        Component(runner, "Supervisor", "LangGraph", "Re-enters each turn, guards, routes, interrupts")
        Component(flows, "Flow subgraphs F1 to F23", "LangGraph", "One action per node, pure decisions, explicit handoffs")
        Component(domain, "Core domain", "Module", "Score, price, book, consent, quiet hours, send window, rate limit, loop guard, plan entitlements and voice-minute caps")
        Component(ports, "Ports", "Protocols", "Calendar, SMS, telephony, payments, and the rest")
        Component(adapters, "Mock adapters", "Module", "In-memory or database-backed fakes. Wired here only")
        Component(repos, "Repositories", "Module", "One aggregate each. Tenant from the session setting")
        Component(outbox, "Outbox publisher", "Module", "Writes the side effect in the same transaction")
        Component(assistant, "Personal Assistant Agent", "Python package", "Default desk chat streams one harness turn through the OpenAI port. The LangGraph route stays behind ASSISTANT_LEGACY_GRAPH. Each company has a personal-assistant row. Not F1 to F23")
        Component(dispatchcal, "Dispatch calendar", "Python package", "Technician jobs from appointments, team meetings, quarterly goals, tenant tab layout. Sales calendar reads the same visits")
        Component(governance, "Governance", "Python package", "Versioned policy from packaged docs/agents, shared decisions, verifier, threat screen, retraction, lessons")
        Component(workflows, "Workflow engine", "Python package", "F-node contract, tenant DAG, F1 graph, F2 to F23 module entitlements")
        Component(onboarding, "Client first-run", "Python package", "Owner setup for one company. Creates the first draft through the workflow engine")
        Component(team, "Team access", "Python package", "Invites, fixed Owner Admin and Technician roles, StaffPolicy deny by default. Invitation mail is an outbox row")
        Component(avatar, "Profile avatar", "Python module", "One person's JPEG, PNG, or WebP photo stored in Postgres")
        Component(speech, "Reply speech", "Module", "Voice catalog, character cap, per-tenant rate limit")
        Component(receptcore, "Receptionist conversation core", "Python package", "Call states, slots, code guards, the tool-call verifier, and an off-by-default live transfer adapter. Not wired to live SignalWire calls yet")
        Component(eleven, "ElevenLabsSynthesizer", "Adapter", "Streaming text-to-speech. The key stays on the API")
    }

    Container(voice, "Voice gateway", "TypeScript", "Collect, confirm, delegate")
    Container(worker, "Worker", "Python", "Delivers outbox and scheduled work")
    ContainerDb(db, "Neon Postgres", "Postgres", "RLS, exclusion constraint, queues")
    System_Ext(elevenlabs, "ElevenLabs", "Streaming text-to-speech")

    Rel(voice, routes, "Delegate HTTPS")
    Rel(routes, session, "Requires a session on staff routes")
    Rel(routes, tenancy, "Asks tenancy to bind the tenant")
    Rel(routes, hooks, "Verifies webhooks before bind")
    Rel(routes, runner, "Starts or resumes a turn")
    Rel(runner, flows, "Invokes the active subgraph")
    Rel(flows, domain, "Applies rules")
    Rel(flows, ports, "Calls a port")
    Rel(ports, adapters, "Implemented by the mock wired at startup")
    Rel(adapters, repos, "Persist through repositories")
    Rel(repos, db, "SQL")
    Rel(routes, assistant, "Chat turn and thread history")
    Rel(routes, dispatchcal, "Dispatch calendar reads and writes")
    Rel(routes, dispatchcal, "Sales calendar reads the same appointments")
    Rel(dispatchcal, repos, "Appointments, jobs, meetings, goals, tenant config")
    Rel(assistant, ports, "ModelPort and FleetReadPort")
    Rel(routes, team, "Invite, accept, change role, remove")
    Rel(routes, avatar, "Upload, replace, remove, and serve a personal photo")
    Rel(avatar, repos, "user_avatars under row-level security")
    Rel(team, repos, "Members and invites under RLS")
    Rel(team, outbox, "Queue the invitation. No mail provider")
    Rel(workflows, team, "Read and edit checks")
    Rel(dispatchcal, team, "Schedule checks")
    Rel(assistant, team, "Who may chat")
    Rel(routes, workflows, "Catalog, save, activate, run, and live status")
    Rel(routes, onboarding, "Read, save, skip, or finish first-run setup")
    Rel(onboarding, workflows, "Creates the first draft graph")
    Rel(workflows, domain, "Preliminary lead score")
    Rel(workflows, repos, "Leads, consent, escalations, run rows")
    Rel(routes, governance, "Owner policy, terms, lessons, kill switch, cost cap")
    Rel(assistant, governance, "Prompt, screen, verify, then the model")
    Rel(runner, governance, "Screen inbound text and verify each action")
    Rel(flows, governance, "Deterministic verdict before a side effect")
    Rel(governance, repos, "Policy versions, verdicts, audit_log, quarantine")
    Rel(routes, speech, "Speak one assistant reply")
    Rel(speech, eleven, "When ELEVENLABS_API_KEY is set")
    Rel(eleven, elevenlabs, "POST text-to-speech stream")
    Rel(routes, eleven, "Phone receptionist line, then a signed Play URL")
    Rel(receptcore, ports, "SttPort, LlmPort, TtsPort, CallControlPort")
    Rel(flows, outbox, "Enqueue in the same transaction")
    Rel(outbox, db, "Insert outbox row")
    Rel(worker, db, "claim_pending_outbox, then deliver under RLS")
```

The staff desk is a client of the routes. It is not a component inside the API.

## 6. C4 level 4 — code for the two paths that must not be wrong

These names are the classes the build will create. They are not a claim that the files already exist.

### Booking hold

A double booking has to fail in the database, not in a hopeful check.

```mermaid
classDiagram
    direction TB
    class OfferSlots {
        +run(state) GraphUpdate
    }
    class HoldSlot {
        +run(state) GraphUpdate
    }
    class SlotGuard {
        +hold(command) HoldResult
    }
    class CalendarPort {
        <<protocol>>
        +offerNearest(query) SlotList
        +hold(command) HoldResult
        +release(command) void
    }
    class AppointmentRepository {
        +insertHold(command) Appointment
    }
    class OutboxPublisher {
        +write(event, transaction) void
    }
    OfferSlots --> CalendarPort : asks for three slots
    HoldSlot --> SlotGuard : one hold command
    SlotGuard --> CalendarPort : hold
    CalendarPort --> AppointmentRepository : insert inside the transaction
    AppointmentRepository --> OutboxPublisher : calendar write follows the hold
```

`AppointmentRepository.insertHold` inserts with `tenant_id` from the database session. Postgres rejects an overlap with a GiST exclusion constraint on tenant, technician, and time range. `HoldSlot` then either creates the job or releases the hold and asks for new slots. The route functions that choose those branches do not call the port.

### Quote price

The model may choose a SKU and a quantity. The server computes money.

```mermaid
classDiagram
    direction TB
    class DraftQuoteLines {
        +run(state) GraphUpdate
    }
    class QuotePricer {
        +price(command) PricedQuote
    }
    class CatalogPort {
        <<protocol>>
        +lookup(sku) CatalogItem
    }
    class ApprovalGate {
        +decide(priced, policy) Approval
    }
    class QuoteRepository {
        +save(priced) Quote
    }
    DraftQuoteLines --> QuotePricer : sku and qty only
    QuotePricer --> CatalogPort : lookup unit price and cost
    QuotePricer --> ApprovalGate : margin and total
    DraftQuoteLines --> QuoteRepository : persist the priced quote
```

`ApprovalGate` returns "send", "owner review", or "repair". The graph interrupts for the owner. The voice gateway reads the stored total when it speaks. See [ADR 0006](../adr/0006-server-side-catalog-pricing.md).

### Personal Assistant Agent turn

The owner or a dispatcher sends one line. The tenant is already bound. The graph does not pick a tenant and does not write journey tables.

```mermaid
classDiagram
    direction TB
    class AssistantService {
        +send(role, userId, threadId, text, modality) Turn
    }
    class AssistantGraph {
        +invoke(state) TurnState
    }
    class AgentLoop {
        +turn() RunResult
    }
    class ModelPort {
        <<protocol>>
        +respond(request) ModelReply
    }
    class FleetReadPort {
        <<protocol>>
        +counts() Counts
        +listRecords(kind, limit) Records
    }
    class ChatNextSteps {
        +propose(fleet, threadId) Suggestions
    }
    AssistantService --> AssistantGraph : only when ASSISTANT_LEGACY_GRAPH=1
    AssistantService --> AgentLoop : default desk chat
    AssistantGraph --> FleetReadPort : snapshot for this tenant
    AssistantGraph --> ModelPort : mock or OpenAI
    AssistantGraph --> ChatNextSteps : up to three next steps
```

`MockModelAdapter` is used when `OPENAI_API_KEY` is empty. Amounts in that reply are copied from the fleet snapshot. See [ADR 0015](../adr/0015-personal-assistant-agent.md).

### Owner-confirmed actions

Mid-answer lookups: when the model asks for data, `ToolLoop` (`northcrest_assistant/tool_loop.py`) runs a read-only tool from an allowlist through `ToolRunner`, feeds the result back and continues, up to four rounds. Write and proposal tools are never offered in chat. Each lookup reaches the desk as an SSE `activity` event. Lead creation from chat: for the owner role only, `ToolLoop` also offers `create_lead` (`northcrest_assistant/lead_intake.py`, saved by `PostgresLeadWriter`: a contact, reused when the email, phone, or name is already on file, then a lead at stage `new` with source `assistant`). The owner's live chat line keeps the phone and email they typed, so `create_lead` can save those fields. When several live contacts share that name, the writer keeps the one that already has an email or phone, then the earliest created. If the reused contact is missing email or phone, the writer fills the blank from the new lead. The chat rules tell the model to ask for details a few at a time, ask once more for what is missing, and create the lead as soon as the owner gives the details or says that is all. The owner's request is the permission, so there is no confirm card. Name is the only required field, bad emails, phones and budgets go back to the model as a reason so it asks again, and one lead is made per turn. While lead talk is under way the card-based `add_contact` proposal is skipped.

Calendar from chat: for the owner role, `ToolLoop` also offers `schedule_meeting` (`northcrest_assistant/calendar_intake.py`, saved by `PostgresCalendarWriter` into `team_meetings`, the table the Calendar page reads under Team meetings). The live prompt carries the current time in the company time zone, and a time with no offset is read in that zone. The owner's request is the permission, so there is no card, and the card-based `create_meeting` proposal is dropped so a meeting is never added twice. The agent is told never to say a meeting is scheduled unless the tool returned `scheduled: true`.

Save tools from chat: the owner role's `ToolLoop` gets a registry of `WriteTool`s (`northcrest_assistant/write_tools.py`). Each has a spec, a progress label, a per-turn limit and a save function, and a bad detail raises `Rejected` so the model asks the owner again. The tools are `create_lead`, `schedule_meeting`, `add_contact`, `add_company`, `create_task`, `create_quote`, `create_invoice` and `add_goal`. Checks live in `lead_intake.py`, `calendar_intake.py` and `desk_intake.py`, and `PostgresDeskWriter` saves them where the screens read: companies (migration 0023, one row per name, one primary contact) on Sales > Companies through `GET /v1/sales/companies`, tasks on the Calendar page under Tasks (`tasks` in the calendar board payload, `POST /v1/dispatch/tasks/{id}/done`), goals under Quarterly goals, and quotes and invoices as drafts (status `draft`, never sent). Asking for it is the permission, so there is no card. Email stays behind the confirm card.

Calendar changes (owner and dispatcher): `DELETE /v1/dispatch/meetings/{id}` and `/goals/{id}` and `/tasks/{id}` soft-delete (set `deleted_at`). `POST /v1/dispatch/tasks` and `PATCH /tasks/{id}` add and change tasks. `POST /jobs/{id}/move` moves a technician visit and refuses a time that overlaps another visit for the same technician; `POST /jobs/{id}/cancel` sets the visit to `cancelled`, and cancelled visits leave the board. On the Calendar page the week and month views accept drag and drop (`features/dispatch/move.ts`): a drop on a day keeps the entry's length, a drop in a week column also sets the time, snapped to 15 minutes. The detail panel no longer dims the page.

Calendar tabs: two more tabs, `personal` and `all`. Migration 0029 adds `team_meetings.calendar` (`team` or `personal`). A personal entry is returned, edited and deleted only for the person who created it; a PATCH that omits `calendar` keeps it. The chat `schedule_meeting` tool takes `calendar: personal` when the owner says it is private. The All tab shows technician visits, team meetings, the signed-in user's personal entries and goal markers together. Entries are colored by kind (`features/dispatch/tone.ts`): job sky, team violet, personal green, goal amber, with a legend under the board. A company that already saved a tab layout keeps it until Settings adds the new tabs.

Invoice dashboard (`/invoices`, owners and dispatchers; technicians and admins get 403): package `packages/invoicing/northcrest_invoicing` with `rules.py` (pure state, flag, next-action and matching rules), `board.py` (dashboard cards, work queues, cash timeline, review queue), `receivable_actions.py` and `payable_actions.py` (every change writes a line to `invoice_events`), `automation.py` and `settings.py` (reminders, recurring invoices, approval routing, PO matching, payment reconciliation; each is optional and shows its own status), and `capture.py` (reads supplier invoice text). HTTP is `/v1/billing/*` (`apps/api/northcrest_api/billing_routes.py`); the Postgres adapter is `packages/db/northcrest_db/invoicing_store.py`. Migration 0030 adds customer invoice columns (number, sent/viewed/paid times, dispute reason, reminder state, pay link), payment kind/method/date, and the tables `supplier_invoices`, `spend_records` (purchase orders and expenses), `invoice_events`, `recurring_invoices`, `invoice_settings`. Overdue is worked out from the due date, never stored. A disputed invoice, a possible duplicate, a total that does not match its purchase order, and a missing field are never cleared by a payment, a reminder or an automation: a person records the decision (duplicates and mismatches) or fills in the detail (missing fields), and approval, scheduling and payment stay blocked until then. A payment is auto-reconciled only when the automation is on and exactly one open invoice has that balance; otherwise it waits in the review queue with its evidence. Reminders and "send" record a queued event; real email delivery and the online payment link (a sample address) need a provider that is not connected yet. The front end is `features/invoicing/` (`BillingPort`, API and mock adapters, `engine.ts` mirrors `rules.py` for demo mode).

Finance insights (phase 1 of the finance brief), tabs Insights, Forecast, Month-end and Controls on `/invoices`: `features/invoicing/insights.ts` holds pure functions over the receivable and payable rows, so each figure carries the invoices behind it. They give AR and AP aging by customer and supplier, slow-payer detection from paid invoices (paid date against due date), DSO, DPO, average days to get paid, a working-capital estimate and invoiced-by-month, a rolling 13-week cash forecast with scenarios (customers pay later, bills paid later, count disputed), reason-bearing flags for unusual bills, a derived month-end checklist with owners, and a plain-language summary where every line links to its records. The forecast counts only invoices and bills already on file; opening cash is typed by the owner because no bank is connected; disputed and duplicate items are listed as left out, with the reason. Controls shows approval routing, which automations touch money records, and the audit history (`GET /v1/billing/audit`, newest events from `invoice_events`). Receivable rows now carry `issued_on` and `paid_on`, and payable rows `received_on`.

Finance costs and planning (phase 2 of the finance brief), tabs Expenses and Profit plus additions to Forecast, Month-end and Controls: migration 0031 adds `expenses`, `budgets` and `compliance_items`, a `category` on `supplier_invoices`, and widens the `invoice_events` subject kinds. `finance_actions.py` and `finance_board.py` in the invoicing package hold the writes and reads; routes are `/v1/billing/expenses`, `/budgets` and `/compliance`. An expense is entered by hand or from pasted receipt text (`capture.read_receipt_text` reads vendor, total and date; a receipt without a total is refused and the person types it). It waits for approval and counts toward costs only once approved: an owner approves any expense, anyone else only one under $500 that they did not submit, and a rejection needs a reason. Only an owner sets budgets. Every expense, budget and compliance change writes an `invoice_events` line. Margin, burn and runway, budget against actual with alerts and month-end pace, profitability by customer and job, and the hire, price and loan what-if scenarios are pure functions in `features/invoicing/finance.ts`, so each figure lists the records behind it. Runway is shown only when the owner has typed cash and net burn is positive. Costs not tied to a job are listed as such, not spread. Tax and compliance dates are entered by the owner and the seeded ones are placeholders to confirm with an accountant.

Bank, early-pay discounts and tax preparation (phase 3 of the finance brief), tabs Bank and Tax prep plus a panel on Insights: migration 0032 adds the `bank_lines` table, `discount_pct` and `discount_days` on `supplier_invoices`, and the `bank` audit kind. No bank is connected, so a person pastes or uploads a statement (date, description, amount; money out is negative). `bank.py` reads it, skips repeats, and `decide` matches a line to a record only when exactly one open record has the same amount (or the description names one of several); anything else waits for a person with a reason and a short list of nearby records. `bank_actions.py` imports, matches, unmatches and ignores (an ignore needs a reason); `finance_board.py` reads the board; routes are `/v1/billing/bank`, `/bank/import`, `/bank/{id}/match|unmatch|ignore`. A match is evidence only: it never marks an invoice paid or changes a bill. Early-pay terms ("2/10 net 30", "2% if paid within 10 days") are read from invoice text by `capture.read_discount` or typed on the supplier invoice; `discountOffers` in `features/invoicing/finance.ts` shows the saving, the deadline counted from the day received, and the yearly rate it is equivalent to, and holds a flagged bill for review. Tax prep is pure functions in `features/invoicing/tax.ts`: revenue when an invoice is fully paid, costs by category, vendors over a placeholder watch level, a set-aside amount only from a rate the owner types, and a year-end CSV that states its basis. It is not tax advice and files nothing. Month-end gains a bank task. Not built: a live bank feed, payroll and payroll tax (no employee or provider data), sales tax, and real receipt scanning (OCR).

Lead intake and texting (migration 0033): tables `lead_sources`, `intake_events`, `texting_settings`, `sms_automations`, `sms_messages`, plus `source` and `evidence` on `consent_records`. Leads arrive two ways. A signed webhook `POST /v1/webhooks/leads` (forms, Zapier, Make) is authenticated by a per-source key shown once and stored only as a SHA-256 hash; keys can be rotated or turned off. Meta lead ads use `GET/POST /v1/webhooks/meta`: the verify challenge uses `META_VERIFY_TOKEN`, each delivery must carry a valid `X-Hub-Signature-256` made with `META_APP_SECRET`, and the lead itself is fetched from the Graph API with `META_PAGE_ACCESS_TOKEN`; the Page ID maps to a tenant through a SECURITY DEFINER lookup. `intake.py` cleans phone and email and flattens Meta answers; `intake_service.py` rejects leads with no phone or email, drops repeats (external id, or a fingerprint of phone, email, problem and source), reuses an existing contact, and logs every outcome in `intake_events`. Texting consent is never assumed: it is recorded only when the source says the person agreed and supplies the wording they saw, and that wording is kept as evidence. A later STOP always wins over a new form; only a START reply re-grants. `texting.py` sends through `SmsPort`-style providers (`MockSms` by default; `SignalWireSms` when `SIGNALWIRE_PROJECT_ID`, `SIGNALWIRE_API_TOKEN` and `SIGNALWIRE_SPACE` are set), checks consent and quiet hours (default 20:00 to 08:00 in the tenant's timezone; held texts go out when it ends), and runs two automations (first text, follow-up) that are off by default and fire once per lead. SignalWire webhooks (`/v1/webhooks/signalwire/sms` and `/status`) are verified with `X-SignalWire-Signature` using `SIGNALWIRE_SIGNING_KEY` and `PUBLIC_BASE_URL`; STOP, START and HELP are handled, and the HELP reply is whatever the owner typed (empty means none). Screens: Settings, Lead sources and Texting. Owners change settings; owners and dispatchers read and send. Template wording and the HELP reply are placeholders for Arnold or counsel. Not done: carrier registration (A2P 10DLC), a live SignalWire or Meta account, and real credentials; until they exist the mock sender records messages as sent and nothing leaves the system.

Import wizard (migration 0034): Settings, Import your data, at `/import`, in three steps: pick where the data lives, drop in files (or paste rows), check and import. It reuses the existing import engine in `packages/imports` and adds: `POST /v1/imports/detect`, which lists every sheet of an xlsx (or the one csv) with its columns, a guess at whether it holds leads or visits, and suggested column matches; a `sheet` field on `dry-run` and `preview` so each sheet is its own import; richer column synonyms (`fields.py`, for example Cell # is Phone, Zip Code is ZIP, Lead Status is Stage); first and last name columns joined into one name; CRM stage words ("Closed Won", "Proposal Sent") read as this app's five stages; comma, tab, semicolon and pipe delimiters; limits of 10 MB and 5,000 rows per file. The check returns counts (ready, new people, people already in the app, repeat rows, rows needing a fix) and the first 50 problems. Rows that need a fix are skipped on save. Imported rows carry `import_batch_id` (contacts, leads, appointments), so `GET /v1/imports/history` and `POST /v1/imports/undo` can soft-delete a whole import for 7 days; a person stays if anything live still points at them, and an undone import cannot be committed again. Imports still never grant texting, email or call consent. Not built: one-click Connect for CRMs (needs developer-app registration with each vendor, or a sync service), zip uploads, and importing customers, jobs or invoices as their own kinds beyond leads and visits.

Account connections and setup checklist (migration 0035): `crm_connections` holds one sealed OAuth connection per tenant and provider (HubSpot first). Tokens are encrypted with Fernet using a key derived from `CONNECTOR_SECRET` (`northcrest_core/sealed.py`); without that secret nothing can be stored. `northcrest_adapters/hubspot.py` builds the sign-in address (scope `crm.objects.contacts.read` only), exchanges and refreshes tokens, and pages through contacts. Routes in `connection_routes.py`: `POST /v1/connections/hubspot/start` (owner only; the `state` is an HMAC-signed, 10-minute token carrying tenant and user), `GET .../callback` (verifies the state, stores sealed tokens, redirects to `/import?connected=hubspot`), `GET .../export` (refreshes an expired token, pulls up to 5,000 contacts and returns them as the same CSV a person would export, so the wizard's detect, check, import and undo apply unchanged), and `POST .../disconnect`. HubSpot redirects to `{PUBLIC_BASE_URL}/v1/connections/hubspot/callback`. The desk public proxy forwards only that callback; start, export, and disconnect stay on `/api/backend`. HubSpot lifecycle and lead-status words are mapped to the five stages; words with no match become blank, never an error. `GET /v1/setup/status` powers Settings, Connect your accounts: for SignalWire, Meta and HubSpot it lists the steps, which Railway variables are set (names only, never values) and the exact web addresses to paste into each vendor. New variables: `HUBSPOT_CLIENT_ID`, `HUBSPOT_CLIENT_SECRET`, `CONNECTOR_SECRET`, `WEB_BASE_URL` (where the browser returns after sign-in; defaults to `PUBLIC_BASE_URL`). Not done: a live HubSpot developer app, other CRMs (the provider list and table check are ready for more), and syncing changes after the first pull.

Starting with no demo data: `python -m northcrest_db.seed` now creates the fictional companies and people only when `SEED_DEMO_DATA=1` (CI, `scripts/dev.sh` and `docker-compose.yml` set it). Otherwise it runs `bootstrap.py`, which creates the platform admin (when `PLATFORM_ADMIN_PASSWORD` is set) and, when `COMPANY_NAME`, `OWNER_EMAIL` and `OWNER_PASSWORD` are all set, one real company with its owner. It only creates what is missing, so it is safe on every start, and the new owner sees first-run setup. `northcrest_db.purge_demo` is a manual tool for a database that already holds demo data: it lists, then with `--yes` removes, Summit Peak and Red Mesa completely and the demo records of North Crest (keeping the platform admin, workflows and module switches), and refuses to run when no real owner exists. `infra/docker/start-api.sh` runs it automatically, once, when `PURGE_DEMO_ON_START=1`; if it refuses, the API still starts and the message is in the deploy log. The lead simulator's stored message now names the signed-in company instead of Summit Peak.
iPhone app shell and push notifications (migration 0036): `apps/mobile` is a Capacitor project (generated `ios/` included) whose web view loads the deployed desk from `CAP_SERVER_URL`, so web deploys reach the app without an App Store release. The shell sets the push entitlement, the remote-notification background mode, the microphone usage text and the AppDelegate token hand-off; `contentInset` is `always` so the page stays clear of the notch and home bar. The web app reaches native features only through `window.Capacitor` (`features/native`): `PushRegistrar` refreshes the token each launch when notifications were already allowed and opens the screen named in a tapped notification (only paths inside the app are accepted); Settings, Phone notifications asks for permission when a person presses the button, never at launch. `device_tokens` holds one row per signed-in phone (unique live token, RLS by tenant; `app_release_device_token` frees a token held by another company when a phone changes hands). `POST /v1/devices`, `/v1/devices/remove`, `/v1/devices/test` and `GET /v1/devices/status` manage it; sign-out removes the phone. `apns.py` signs an ES256 token from the `.p8` key (reused for 40 minutes), posts over HTTP/2 to Apple's production or sandbox host (`APNS_ENV`), and treats 410 or BadDeviceToken as a dead phone to forget. Without `APNS_*` variables a recording sender is used and nothing leaves the system. `PushService.notify_office` pings owners and dispatchers when a lead arrives (`IntakeService`) and when a non-keyword text arrives (`TextingService`); the title and body carry no name, number or message, and a push failure is logged and never stops the lead or text from being saved. Sales and Customers screens: `/sales` shows leads and companies together (the old Companies tab and `?view=companies` land there) beside the Pipeline tab. `/customers` is its own CRM list from `GET /v1/sales/customers` (owner and dispatcher): a person counts as a customer when they were imported, or once they have a won lead, a non-draft invoice, or a job, and the list shows job count, invoiced, still owed (sent, unpaid invoices only) and last activity. The assistant `fleet_counts.customers` uses the same definition. A new lead still lives in Sales.

Not done: the Apple Developer account and keys, Face ID unlock, in-app account deletion, App Store assets and review, notification preferences by type, and Android.

Online card payments (migration 0037): sending an invoice with Online payment on gives it a private `pay_token` and a link, `{PUBLIC_BASE_URL}/v1/pay/{token}`. The link is public; `app_resolve_pay_token` (SECURITY DEFINER, ids only) finds the invoice, and each visit reuses the open Stripe Checkout Session for what is still owed (migration 0069), so two tabs share one payable page. If the balance changes or the session expires, the old session is expired at Stripe before a new one is offered. A session that is already paid is never replaced by a new charge. The create call sends a stable `Idempotency-Key` derived from the invoice and the amount in cents, so a timeout retry does not open a second session for that same amount. Stripe API v1 keeps that key for at least 24 hours. If Stripe replays an expired session, the adapter opens a new one with a follow-up key. No card data touches this app. `POST /v1/webhooks/stripe` checks `Stripe-Signature` (HMAC of timestamp plus raw body, five-minute window) and, on `checkout.session.completed` for an invoice with `payment_status` paid, records a card payment once (`payments.external_id` is unique, so a repeat delivery changes nothing) and lowers the balance through the same `apply_amount` a hand-entered payment uses. Product subscription events on that endpoint are described under Plan entitlements. A payment larger than the balance is left as an event for a person to review. Without `STRIPE_SECRET_KEY` the pay page still loads with the company name, invoice title and amount owed, and says online payment is not turned on. Needs `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`; Settings, Setup lists both.

Phone receptionist (migration 0038): SignalWire Voice calls the API directly with TwiML; the Node voice gateway is not on the call path. `POST /v1/webhooks/signalwire/voice` (answer), `/voice/turn` (each thing the caller said, from SignalWire's speech recognition), `/voice/dial` (after a transfer attempt) and `/voice/status` (call ended) all check `X-SignalWire-Signature` and find the company from the dialed number (the same number as texting, through `app_resolve_sms_number`). `VoiceService` (`packages/sales/northcrest_sales/voice.py`) is a fixed script, not a model: it says it is automated, asks what the caller needs, their name and the address or ZIP where the work is (filler such as "yes" is not accepted as a name or problem and the question is asked again, up to two times), reads the details back and waits for yes or no (one "no" starts over; a second one saves the lead marked as unconfirmed), and saves a lead for the calling number with the ZIP in its postal code (`IntakeService.ingest`, source Phone call, id `call:<CallSid>` so a repeat saves nothing). During open hours, saying person or representative dials the owner's transfer number; a gas, smoke or flood word dials it at any hour and marks the lead URGENT. After hours it only takes a message. Two silent turns end the call politely. Caller audio is never recorded. Spoken lines use ElevenLabs when `ELEVENLABS_API_KEY`, `PUBLIC_BASE_URL`, and `SIGNALWIRE_SIGNING_KEY` are all set. The voice is `ELEVENLABS_VOICE_ID` (default Hailey `VrUPKj92idNr4XrmO032`) through the same `ElevenLabsSynthesizer` the desk uses. `VoiceService` does not call the Personal Assistant, its budget, or its browser fallback. The line is synthesized before TwiML is returned, kept in a process-local cache keyed by voice id and a hash of the text, and referenced with `<Play>` at `GET /v1/webhooks/signalwire/voice/audio/{token}`. The token is HMAC-SHA256 over the voice, the text, and a ten-minute expiry, using `SIGNALWIRE_SIGNING_KEY`, so the route is not an open text-to-speech proxy. A missing setting, a timeout, or an ElevenLabs error falls back to `<Say voice="Polly.Joanna">` and the call continues. `voice_settings` (one row per company: on or off, transfer number, open days and hours, greeting, closed message, emergency words) and `call_logs` (one row per call) are tenant-isolated. Owners change settings; owners and dispatchers read the calls at Settings, Phone receptionist. New leads and urgent calls push to office phones. When the call ends, SignalWire's CallDuration is rounded up to whole minutes and stored on that company's monthly voice usage. A company already at its plan cap hears a short line and the call ends. A repeat status callback does not add those minutes again.

Receptionist company facts (not on the live call path): code answers hours, a configured visit fee, and a service-area check from company settings. A missing setting is spoken as unknown and the caller is offered a person. A price quote beyond the visit fee goes to a person. See [ADR 0049](../adr/0049-receptionist-code-owned-facts.md).

Receptionist conversation core (not on the live call path): `packages/ports/northcrest_ports/voice_cascade.py` defines `SttPort`, `LlmPort`, `TtsPort`, and `CallControlPort`. `packages/sales/northcrest_sales/receptionist/` holds the nine call states (`GREET`, `UNDERSTAND`, `TRIAGE`, `COLLECT`, `OFFER_TIMES`, `CONFIRM`, `CLOSE`, `TRANSFER`, `EMERGENCY`), slot tracking, and code guards. Each state names its goal, required slots, allowed tools, and exits. Slots may arrive in any order, a filled slot is not asked again, and a correction changes one field. Emergency is a keyword OR a classifier hit. Reported smoke from equipment or the building is an emergency. When it is unclear whether smoke is happening now inside the building, the call is treated as an emergency. A negated mention, a past event, an outside source, and a detector with no danger cue stay ordinary turns. A detector sounding with smoke, heat, or a burning smell stays an emergency. A carbon monoxide alarm stays an emergency. A tool is refused when the current state does not allow it, when arguments fail the schema, or when the model supplies a tenant id. A spoken price, arrival time, or booking is blocked unless a tool result returned that fact. The model-facing tools are `get_availability`, `book_appointment`, `transfer_to_human`, and `take_message`. Booking stays off by default, so the two calendar tools are hidden until a later PR. Transfer is shared: the model may call `transfer_to_human`, and code forces a transfer on a request for a person, two failed understands, repeated tool failures, an upset caller, or a human-judgment topic. The hold line is announced before the transfer port dials. The human gets a short summary. An unanswered transfer becomes an urgent callback when the message saves. If nobody answers and the message does not save, the caller hears a follow-up line and the outcome is recorded as needing follow-up. An emergency speaks the unchanged safety line alone, before the dial, and does not speak the hold line. After that line, the same shared transfer starts. If nobody answers and the message does not save, the emergency follow-up tells the caller to call back once they are safe, not to stay on the line. The call then sits in `TRANSFER` because that is the shared transfer exit, and the emergency flag stays set so booking cannot resume. `run_tool` refuses every model-requested tool while that flag is set. The code-owned on-call transfer and message save still run. Model, code, and verifier triggers all use `CallSession.begin_transfer`, at most once per call at a time. The human summary is built by code from collected slots; unknown fields are said to be unknown. A SignalWire live transfer adapter can dial the tenant `voice_settings.transfer_number` with a 20 second timeout and a press-1 accept. It stays off unless `RECEPTIONIST_LIVE_TRANSFER=1`. Hours follow the Gather rule: non-urgent transfers dial only while the office is open; an emergency may dial at any hour. See [ADR 0053](../adr/0053-receptionist-live-transfer.md). Offers are at most two slots from the tool result. A repeated sentence is dropped before it is handed on for speech. Before a tool runs, `decide_receptionist_tool_call` checks the state, the argument schema, the collected slots, the offered times, and caller confirmation. Each decision carries a stable reason code and an operator message that is logged and not spoken. A valid transfer is never blocked. A spoken saved-detail or transfer claim is blocked unless a tool result supports it. See [ADR 0051](../adr/0051-receptionist-tool-call-verifier.md) and [ADR 0052](../adr/0052-receptionist-transfer-outcome.md). The same model call may add an unspoken `LABEL reason=...` line. `none` means no person is needed, and code derives yes or no from that reason. The label comes first, commas between fields are accepted, and label text is stripped even when the prefix is missing. A missing or malformed label is logged. Code ignores a needed-person label when the caller asked for a visit, a settings fact, or a message. An explicit request for a person still transfers. A declined topic does not force a transfer. A missing refund still transfers. The verifier can require a transfer from the rules, the tool call, or a valid label. See [ADR 0054](../adr/0054-receptionist-person-label.md). An in-memory sentence match starts when the caller's turn ends and is used when the match itself finished within its time limit, even if Luna took longer. The match flags a person only when it beats the closest ordinary example by a development-set margin. A weak match does not transfer when the label says none. The stored limits are threshold 0.50, margin 0.04, and strong margin 0.30, tested on `text-embedding-3-small`. `build_live_person_matcher` embeds the example phrases once per process and is not connected to live calls. See [ADR 0055](../adr/0055-receptionist-person-embeddings.md). The live Gather path in `voice.py` is unchanged. See [ADR 0046](../adr/0046-receptionist-conversation-core.md) and [ADR 0047](../adr/0047-receptionist-tool-contract-and-transfer.md).

Receptionist Deepgram Flux speech-to-text (not on the live call path): `DeepgramFluxStt` in `packages/adapters/northcrest_adapters/deepgram_flux.py` implements `SttPort`. It opens `wss://api.deepgram.com/v2/listen` with `model=flux-general-en`, `encoding=mulaw`, `sample_rate=8000`, and `mip_opt_out=true` on every connection. Flux turn events map to `speech_started`, `partial`, `likely_end_of_turn`, `turn_resumed`, and `end_of_turn`. Partial transcripts and the end-of-turn timestamp stay on the adapter. Connect timeout, read timeout, and bounded reconnect raise `SttFailure`. A missing `DEEPGRAM_API_KEY` raises only when the adapter is built. Live Gather calls are unchanged. See [ADR 0048](../adr/0048-deepgram-flux-stt.md).

Receptionist streaming text model (not on the live call path): `OpenAIVoiceLlm` in `packages/adapters/northcrest_adapters/openai_voice_llm.py` implements `LlmPort` with streaming Chat Completions. `ReceptionistTurn` sends only the current state's instructions and tools, makes one model call per turn, and one follow-up after a tool result. The model name comes from `RECEPTIONIST_MODEL`, never `ASSISTANT_MODEL`. If `RECEPTIONIST_MODEL` is empty, the receptionist uses `gpt-5.6-luna`. An unknown name raises. Allowed names are `gpt-5.6-luna`, `gpt-4.1-mini`, `gpt-6-luna`, `claude-haiku-5-5`, and `claude-sonnet-5-5`. `AnthropicVoiceLlm` streams the Messages API. Haiku sends `thinking` `disabled`. Sonnet 5.5 rejects `disabled`, so it sends `between_tools`. The Claude key is `ANTHROPIC_API_KEY`. The default receptionist model stays `gpt-5.6-luna`. See [ADR 0050](../adr/0050-receptionist-anthropic-benchmark.md). `gpt-4.1-mini` is deprecated and shuts down on 2027-01-14. The benchmark is `python3 -m northcrest_sales.receptionist.benchmark`. `--fake` needs no key. A live run needs `OPENAI_API_KEY`, `--repeat`, and `--min-model-turns 100`. The first live run at `091846d` picked `gpt-5.6-luna`. The live adapter uses a 4 second timeout and no retries, so a hung or rate-limited call fails instead of waiting. Repeated and near-duplicate sentences are dropped as each sentence completes, before a speech handoff. The benchmark counts the raw doubles. `--rpm` waits before the turn timer starts. Tool accuracy counts only turns that need a tool. Understanding is scored from labelled reply cues. Sequential and concurrent timings stay separate. Code slot extraction is reported apart from model tool choice. The service-area guard allows questions and uncertainty, and still blocks a definite in-area or out-of-area claim without a confirming tool result.

More connections (migration 0039): Salesforce and Jobber use the same sealed OAuth pattern as HubSpot (`connector_routes.py`: `/v1/connections/{provider}/start|callback|disconnect|export`). Their records are turned into the same CSV a person would export (`records_csv`) so the import wizard's checks, dry run and undo apply unchanged; the wizard shows a Connect panel for HubSpot, Salesforce and Jobber. Salesforce keeps its instance address in `crm_connections.meta`. QuickBooks adds a customer, an invoice and, once an invoice is paid, a payment through `POST /v1/connections/quickbooks/sync` (25 at a time, never twice: `invoices.quickbooks_id` and `quickbooks_paid`); it never edits or deletes anything in QuickBooks, and the company id (`realmId`) rides in `meta`. The Plaid bank feed uses Plaid's hosted sign-in, so the bank login happens on Plaid's page: `POST /v1/bank-feed/link` stores the link token in a pending connection, the signed callback exchanges it for a sealed access token, and `POST /v1/bank-feed/sync` reads settled transactions with a stored cursor, flips Plaid's sign (money out is positive there), and passes them as statement lines through the same import and matching as a pasted statement, so duplicates and uncertain matches behave exactly as before. Settings, Connect your accounts shows a Books and bank panel for QuickBooks and the bank, and a checklist item for each service. Vendor redirects land on `{PUBLIC_BASE_URL}/v1/connections/{salesforce,jobber,quickbooks}/callback` and `{PUBLIC_BASE_URL}/v1/bank-feed/callback`. The desk public proxy forwards only those exact callbacks (plus HubSpot); start, export, sync, link, and disconnect stay on `/api/backend`. The company still comes from the signed 10-minute `state`, never from the query string. None of the five has been run against a live account from this repo.

Permission levels and the action ledger: every save tool has a `Policy` in `northcrest_assistant/permissions.py` (level 1 read only, 2 organize inside the app, 3 external or committing, 4 the owner's own decision). `ToolLoop` asks `permissions.refusal(tool, role)` before any write runs, so an unknown tool, a level-4 tool or a non-owner role is refused on the server and the reason goes back to the model. Each attempt writes one `action_log` row (migration 0024: agent, tool, level, approval basis, state, result or error, actor). Confirm-card answers write to the same ledger through `ActionService`. `GET /v1/assistant/approvals` returns `{pending, recent}` for the owner, and the Approvals page (`/approvals`) shows pending cards with Approve and Reject beside the activity timeline. A ledger failure is logged and never stops the owner's request.

Insights (read-only, owner only): `northcrest_assistant/insights.py` holds plain rules over the owner's own records, with no model call. It sorts inbound messages into urgent, complaint, billing, quote, scheduling and general with a draft reply (never sent; message text is treated as untrusted and only displayed), ages open invoices with follow-up drafts, flags leads quiet for 5 days, low private ratings and vendor contracts renewing within 60 days, and ranks these as recommendations that each say why. It also writes the morning or end-of-day briefing text. `PostgresInsights` reads the data, `GET /v1/insights/overview` and `/details` serve it to the Insights page, and `/v1/insights/vendors` lists, adds and ends vendors (table `vendors`, migration 0025). Pages: `/insights` and `/vendors`.

Daily briefings: `northcrest_assistant/briefing_schedule.py` decides which briefing is due in the company's own time zone. Defaults are morning from 6:00 and end of day from 17:00; the owner can change those hours. `ensure_briefing` reads `tenant_automation_settings` and writes the briefing once per company per day into `briefings` (migration 0026, unique on company, kind and date, so repeats change nothing). The worker (`apps/worker/northcrest_worker/briefings.py`) runs it every 5 minutes for every company through the `briefing_tenants()` function, since the worker role cannot list companies under row security. `GET /v1/insights/overview` reads the stored briefing and writes it itself if the worker has not yet, so the page works even without a worker.

Automation schedule and appointment reminders (migration 0059): each company has one `tenant_automation_settings` row: time zone, briefing hours, reminder offsets (default 24 and 2 hours), and a send window (default 9:00–19:00 local). `northcrest_core/send_window.py` decides whether an automated reminder may send now or must wait until the next window opening. The worker (`apps/worker/northcrest_worker/reminders.py`) evaluates due offsets with no model call, skips a reminder already stored in `appointment_reminders` (unique on company, appointment and offset), checks SMS consent, and claims one send against the company's monthly SMS cap. Owners read and save the schedule at `GET/PUT /v1/automation/settings` and on Settings. The chat tool `update_automation_schedule` writes the same row.

Briefing email: an owner turns it on from the Insights page (`PUT /v1/insights/briefing-email`, table `briefing_email_optin`, migration 0027). After writing briefings the worker sends each fresh unsent one (made within 6 hours) to opted-in owners over `SmtpMailer` (`EMAIL_SMTP_HOST`, `EMAIL_FROM` and friends, set on the worker service). A briefing is marked `emailed_at` only after every send worked, so a failure is retried on the next run; if there are two opted-in owners and the second send fails, the first can get it twice. With no mail set up nothing is sent and nothing is marked.

Approval hardening (migration 0028): each confirm card stores a SHA-256 of its kind and args (`payload_hash`) and expires after 24 hours. `ActionService.confirm` refuses an expired card (status `expired`) and a card whose stored args no longer match the hash. The owner can approve with edits (`POST /v1/assistant/actions/{id}/confirm` with `{"edits": {...}}`, re-validated by `actions.clean` and re-hashed), or set a card aside (`/defer`, hides it from the pending list for 1 to 168 hours). Chat saves carry an idempotency key (hash of tool and args, stored in `action_log.idempotency_key`); the same save completing again within 10 minutes returns the earlier result marked as a duplicate instead of saving twice.

Money and reputation extras (read-only except one action): `insights.cash_flow` estimates the next 30 days from open invoices and active vendor costs. `insights.reconcile` suggests, for each payment with no invoice, the open invoices of the same amount; the owner applies one with `POST /v1/insights/reconcile`, which checks the amounts, updates the invoice balance and writes a ledger row. Low private ratings get a reply draft, and paid customers who were never asked get a rating-request draft. Neither is sent. The `add_vendor` chat tool saves to the Vendors page.

Editing a sent message sends `edit_message_id` on the stream request. `ThreadStorePort.truncate_from` soft-deletes that owner line and everything after it, and the final event returns `owner_message_id`.

While the reply streams, `AssistantService` starts one parallel model call that turns an instruction ("add a contact, book a meeting tomorrow at 1, email me my week") into up to six proposed actions. A cheap keyword gate skips plain questions, and only the owner role gets proposals. Each proposal is validated in `northcrest_assistant/actions.py` and stored in `assistant_actions` (migration 0022) with status `proposed`. The final stream event carries them as `actions`, and the desk shows one card each with Confirm, Cancel and Confirm all.

`POST /v1/assistant/actions/{id}/confirm` and `/cancel` go through `ActionService`. It locks the row (`FOR UPDATE`), runs the write inside a savepoint, and records `done`, `failed` or `cancelled` with a plain note. Confirming twice runs it once. The browser sends only the id, never the content. Writes: `contacts`, `team_meetings`, `tasks`. Email goes through `SmtpMailer` (`EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_USER`, `EMAIL_SMTP_PASSWORD`, `EMAIL_FROM`). With no host set the receipt says email is not set up and nothing is sent. Mail to the owner's own address skips the consent check; any other address goes through `OwnerSend` and the consent book. Consent, recording and quiet-hours wording stays a marked placeholder.

The `sales_summary` read tool and the "this month" block in the live prompt answer revenue and best-seller questions. Money received counts payments with status paid, succeeded, completed or captured. Best sellers come from accepted quotes.

### Spoken assistant reply

The chat turn stays text. After it, the desk may ask the API to speak that reply. The tenant is the session tenant. No audio row is written.

```mermaid
classDiagram
    direction TB
    class ReplySpeech {
        +describe() Status
        +speak(tenantId, text, voiceId) AudioClip
    }
    class VoiceCatalog {
        +resolve(voiceId) VoiceEntry
    }
    class VoiceBudget {
        +prepare(text) String
        +take(tenantId) void
    }
    class VoiceSynthesizer {
        <<protocol>>
        +synthesize(request) AudioClip
    }
    class ElevenLabsSynthesizer {
        +synthesize(request) AudioClip
    }
    class UnavailableSynthesizer {
        +synthesize(request) AudioClip
    }
    ReplySpeech --> VoiceCatalog : optional voice id
    ReplySpeech --> VoiceBudget : character cap and rate limit
    ReplySpeech --> VoiceSynthesizer : one clip
    ElevenLabsSynthesizer ..|> VoiceSynthesizer : when the key is set
    UnavailableSynthesizer ..|> VoiceSynthesizer : when the key is empty
```

`GET /v1/assistant/voice` reports `available`. `POST /v1/assistant/voice` returns `audio/mpeg` or 503 `Voice unavailable`. The desk fades the clip in and out. See [ADR 0016](../adr/0016-assistant-elevenlabs-voice.md).

## 7. Monorepo layout and package boundaries

One repository. Feature packages, ports, and adapters. Names match the product language. There is no `utils`, `helpers`, `managers`, or `misc`.

```text
apps/
  voice-gateway/     TypeScript. Realtime chat supervisor. No database.
  brain/             Python. Supervisor and subgraph registration.
  api/               Python FastAPI. Composition root. Staff routes and webhooks.
  worker/            Python. Outbox and scheduler entry point.
  admin-web/         Next.js App Router. Staff desk.
packages/
  contracts/         Schemas shared by Python and, as JSON Schema, by the voice gateway.
  core-domain/       LeadScorer, QuotePricer, SlotGuard, ConsentGate, QuietHours, LoopGuard, RateLimit.
  tenancy/           Session binding. The only package that sets the tenant.
  db/                Schema, migrations, RLS, repositories.
  ports/             Protocol per outside capability.
  adapters/          Mock adapters now. Vendor adapters later, same protocols.
  agents/            Supervisor, flow subgraphs, node classes. Imports ports and governance, never adapters.
  assistant/         Personal Assistant Agent. Imports ports and governance, never adapters. Not F1–F23.
  sales/             Sales desk and the phone receptionist conversation core. The core is not on the live call path yet.
  governance/        Shared policy engine, verifier, threat screen, retraction, and lessons.
  verticals/         Home-services pack: YAML config, prompts, tool list. Other verticals are packs, not new graphs.
  observability/     Trace ids, cost counters, redaction.
  evals/             Replay scenarios and the conversation rubric runner.
infra/               Host notes and later config. No live resources from this design.
docs/                This design, ADRs, agent rules.
```

### Who may import whom

| From | May import | May not import |
|---|---|---|
| `agents` | `contracts`, `core-domain`, `ports`, `observability`, `governance` | `adapters`, `db`, FastAPI, a vendor SDK |
| `assistant` | `core-domain`, `observability`, `governance`, its own ports | `adapters`, `db`, FastAPI, the OpenAI SDK, the ElevenLabs HTTP client |
| `sales` receptionist core | `ports` | `adapters`, `db`, FastAPI, the OpenAI SDK, the Personal Assistant |
| `governance` | `observability` | `agents`, `assistant`, `adapters`, `db`, FastAPI |
| `core-domain` | `contracts` | ports' adapters, HTTP, SQL |
| `ports` | `contracts` | adapters |
| `adapters` | `ports`, `contracts`, `db`, `governance`, assistant port types | `agents` |
| `api` | all of the above, as the composition root | — |
| `worker` | `adapters`, `db`, `ports`, `agents` (to resume a flow) | the voice gateway |
| `voice-gateway` | HTTP client and the shared JSON schema | `db`, Python packages, adapter internals |
| `admin-web` | its own UI and the API | the database, LangGraph |

Side effects that leave a module go through the outbox. The publisher writes the row in the same transaction as the state change. The worker is idempotent.

`tenancy` is the only code that executes the equivalent of `set_config('app.tenant_id', ..., true)`. Repositories do not take a tenant id from a caller argument. They use the session setting.

### Self-governance

Every agent uses `packages/governance`. The constitution, guardrails, conditional behavior, and each charter in `docs/agents` are loaded as version 1 of a tenant policy set. Those files stay the source. The setuptools build copies them into `northcrest_governance` package data, because the API image runs `pip install .` and does not keep the repository tree. The loader reads that package data, then `NORTHCREST_DOCS_ROOT` when it points at a directory that contains `CONSTITUTION.md`, then `docs/agents` above the source file. If none of those exist, startup fails and names the three places. The API, the worker, and each agent container share `infra/docker/Dockerfile.api`. The voice gateway image is Node and does not load these files. The owner adds SOPs and policies from Settings. An approved lesson appends a document and bumps the version. Agents cannot approve, and a proposed rule that would loosen consent, isolation, or safety is rejected.

`PolicyEngine` returns allow, require human approval, or deny, with a reason that names the document. Fleet action nodes call it through `DeterministicVerifier` before the handler runs. The Personal Assistant Agent puts the same documents in the system prompt, constitution first and its charter last, and runs the verifier before a tool. An optional model judge is a second call. It may tighten a pass into revise or block. It cannot overturn a block.

`RuleThreatScreen` screens chat, leads, SMS, email, voice, webhooks, and tool results before they are used. Outcomes are allow, sanitize, quarantine, or block. Quarantine rows wait on the owner desk. Untrusted text is wrapped as data, including tool results that are replayed.

A kill switch exists per tenant and per agent. A monthly cost cap defaults to 100.00, the floor of the confirmed hosting budget, until the owner sets another. Token rates default to zero so a vendor price is not invented. When the owner sets rates, `cost_amount` is the token count times those rates. `audit_log` records runs, verdicts, screens, and retractions. The worker role is `NOBYPASSRLS`. It claims outbox rows only through `claim_pending_outbox`. See [ADR 0019](../adr/0019-agent-self-governance.md).

### How the coding rules show up in the build

Arnold's standards were written against a TypeScript service layout. This repo maps them as follows, without loosening the rules.

- One business capability per package. Other code enters through the package's public module.
- Direction is routes, then a runner or service, then a repository. A route file does not contain SQL or pricing rules. A repository does not decide policy. A service does not import FastAPI.
- Construction happens in the API and worker entry points. A node receives the ports it needs. It does not create a client as a hidden global.
- A function does one thing. The default shape is a small method that takes one command object, for example `price(command: PriceQuote)`. Guard clauses keep nesting to about two levels.
- SQL, schema, config tables, tests, and React components may be longer than other functions. They still have one responsibility.
- Python: ruff for format and lint, with a complexity budget that flags tangled functions. Type checking with pyright. Idiomatic types, `Protocol` for ports, classes for adapters, pricers, and repositories.
- TypeScript: Biome, strict `tsc`. The desk and the voice gateway stay in TypeScript.
- Names: packages and files in kebab-case on disk; Python modules in snake_case; functions as verbs; tables in snake_case plural; money columns end in `_cents`; events are dotted past tense (`quote.approved`); routes are plural under `/v1`.
- Status strings are lower snake case and match a database check. Adding a status is a migration and a type together.
- Tests are part of the change that adds the behavior. See section 14.
- Commits use Conventional Commits. No secrets, no live webhook signatures, no real personal data in fixtures.
- Public response shapes live in `packages/contracts` so the desk and the brain share one definition.

## 8. Backend design

### 8.1 Runtime picture

```mermaid
sequenceDiagram
    participant Caller
    participant Voice as Voice gateway
    participant API as API and brain
    participant DB as Postgres
    participant Work as Worker

    Caller->>Voice: Speech or a simulated utterance
    Voice->>Voice: Collect one detail and read it back
    Voice->>API: Delegate structured question
    API->>DB: Set tenant, load snapshot, lock thread
    API->>API: Supervisor START, then one subgraph
    API->>DB: Domain rows, conversation state, outbox
    API-->>Voice: Structured result
    Voice-->>Caller: Speaks the result
    Work->>DB: Claim due outbox or scheduled work
    Work->>API: Resume a flow when a timer fires
```

A text lead skips the voice gateway. The webhook hits the API, the API verifies the signature, resolves the tenant from the key id, stores the lead, enqueues the reply, and returns. The worker sends the first reply. That path does not call a model.

### 8.2 Supervisor

The supervisor is the only graph that knows about more than one flow.

On every turn it starts at `START` with the checkpointed thread:

1. Bind the trusted tenant. Overwrite any tenant id already sitting on the state.
2. Load the business snapshot if this thread does not have one yet.
3. Run `LoopGuard`. Counters are step, tool call, mutation, clarification, and retry. Budgets come from tenant config, with product defaults that are high enough for a full journey and low enough to stop a cycle.
4. If the guard trips, enter F23.
5. If `handoff_state` is human, do not let an agent speak. Enter F22 if a task does not exist yet, otherwise stop.
6. Route on the explicit handoff command, else on `active_agent`.
7. Invoke that subgraph. When it returns, either pause (human interrupt or waiting on the customer), follow the handoff, or finish.

`CompleteOrEscalate` is how a specialist gives the supervisor its thread back: a structured result plus either "done" or "escalate" with a reason. The supervisor decides the next graph.

Handoff command, produced by code, not parsed out of a paragraph:

| Field | Meaning |
|---|---|
| `flow_id` | Target graph name, such as `f5_booking_and_scheduling` |
| `reason` | Short stable code, such as `tier_a` or `emergency` |
| `active_agent` | The specialist who should own the next turn |

There is no edge from a node in F4 to a node in F5. F4 ends on a handoff node. The supervisor enters F5 at that flow's first node.

### 8.3 Subgraph rules

Each flow is one compiled subgraph named as in the build specification.

- An action node does one thing, calls only its named port, and returns a state update.
- A decision is a pure function `route_<flow>_<node>(state) -> label`. Every label has a test.
- A terminal writes `workflow_status` and an event.
- A human-owned step creates an inbox task through `NotifyPort` and interrupts. The graph resumes when that person decides.
- Any outbound SMS, email, or call goes through the consent gate (F19 / `ConsentPort`) first. The send ports call the gate themselves so a forgotten node cannot skip it. A missing flag is not consent. SMS, email, voice, a nudge, a queued message, a payment link, and a bulk send are allowed only when `consent_records` has `granted` true for that channel and address. A caller flag, an override key, and owner approval do not grant it.
- Customer-facing failures also hand off to F22. Tool failures hand off to F23.

Node ids from the flow specification are frozen. The build uses those ids so the map and the graph stay the same thing.

### 8.4 Flows F1–F23

The node-canvas plan for these flows is **Superseded/Cancelled** on 2026-12-15. It was too complex for owners. Owners use the agent orbs, a tone panel, and a status strip. There is no graph in the product plan. The decision is [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The paragraphs below describe the code that is still in the tree. A cleanup pass removes the canvas. They are not instructions to build more of it.

Twenty-three graphs, 118 decision points. The first implementation slice runs F1–F14 for real, and includes F19, F22, and F23 because the core journey already hands off to them. F15–F17 are specified here and built after the core. F18 (tenant onboarding), F20, and F21 are in the design; they land as soon as the core is solid. The digest UI is part of the desk even if some later branches are still thin. The owner-facing first-run is [ADR 0029](../adr/0029-client-first-run.md). It starts after the owner can sign in. F18, creating the company and the login, is a different step and is not that screen.

**F1 Lead capture and routing** — `f1_lead_capture_and_routing`. Every source becomes one tenant-scoped lead. Resolve the tenant from the number, form key, or webhook secret. Unknown tenant: reject, log, alert, stop. Duplicate open lead: merge a note and re-score in F4. Otherwise create the contact and lead idempotently on `external_id`. A live call continues at F3. SMS consent on file continues at F2 by text. Missing SMS consent flags email-only and continues at F2 by email.

The canvas and the engine share one `WorkflowSpec` (`packages/workflows/northcrest_workflows/spec.py`, table `workflow_spec_versions`). Lead capture runs from the steps in that spec, which export from `packages/workflows/northcrest_workflows/f1` and the diagram node ids (`s`, `n1`, `d1`, `f2`, `f2b`, and the rest). A platform admin edits workflows only for the session tenant. The supervisor catalog in `packages/agents` still compiles the journey under the longer node ids. Handoffs from the canvas graph name the next F-node. They do not start that node's graph. F2–F23 are registered modules, not runnable graphs. Each module names one port and uses its Excalidraw diagram as the spec. A row in `tenant_workflow_modules` says whether that tenant may use it. The row is off until a platform admin turns it on. A tenant owner, dispatcher, or technician can read the flags for the session tenant and cannot change them. The app database role has `SELECT` only. Writes go through the `northcrest_platform` role, which is not a tenant staff role. Migration `0011_workflow_modules` creates that role with no password unless `NORTHCREST_PLATFORM_DB_PASSWORD` is set for that run. Databases already at `0011` are not rewritten. The password is rotated with `ALTER ROLE` outside of git, and the API reads it only from `DATABASE_URL_PLATFORM`. See [ADR 0024](../adr/0024-workflow-module-entitlements.md).

**F2 Speed-to-lead** — `f2_speed_to_lead_text_and_email_leads`. Acknowledge in the request, send the first reply from the worker, target under 60 seconds, no model call on the request path. On the stored spec, step `a4` sends the first-touch template on its own after the emergency check `d2` is clear. Step `a3`, the drafted reply, stays in Ask mode. After hours uses the after-hours template and a callback at next open. Emergency keywords jump to F22. A failed send retries with backoff and then email, still through the consent gate. A reply goes to F4. Silence starts a 24-hour nurture timer, then a nudge, and after three touches the lead is cold and handed to F13.

**F3 Inbound call** — `f3_inbound_call_handling_voice`. The voice gateway resolves the tenant from the dialed number and loads the snapshot via the brain. Unknown number: a short polite end, then hang up. After hours: the after-hours script, then the greeting. The greeting includes the recording disclosure only when counsel has supplied it (section 15). A human request goes to F22. The agent captures one slot at a time and confirms it. Emergency urgency goes to F9. Outside the service area: decline and offer the referral list. An existing booking requires verification (two facts, two tries) before F5. A new request goes to F4.

**F4 Qualification and scoring** — `f4_qualification_and_scoring`. `LeadScorer` scores 0–100 from named factors: timeline, budget, readiness, contact quality, and referral. Thresholds default to tier A at 70 and tier B at 40, and they are tenant config. Outside the service area: decline. Missing key slots: at most two follow-up questions. Tier A alerts the closer and holds a priority path into F5. Tier B books through F5 as standard. Tier C gets an info pack and F13.

**F5 Booking and scheduling** — `f5_booking_and_scheduling`. Offer three nearest slots by skill, area, and window. Hold the chosen slot under the database constraint. A conflict releases the hold and offers again. The appointment and job card are created, and the calendar write goes through the outbox. Three failed calendar writes go to F23. Confirmation goes to F6.

**F6 Reminders and no-show** — `f6_reminders_and_no_show`. Schedule T-24h and T-2h. A reply of confirm sends prep notes and hands off to F9. Reschedule returns to F5. Cancel frees the slot and hands off to F13. No reply by T-2h triggers a nudge. Still silent: flag at risk until T+15m, then no-show and a rebook offer. A fee for no-show is not invented; the message uses the placeholder until policy text exists.

**F7 Quote build and approval** — `f7_quote_build_and_approval`. Incomplete notes: ask once for what is missing. Draft lines are SKU and quantity. The server prices them. Unknown SKU or quantity out of bounds: repair once, then the owner. Margin under the floor: needs review. Total over the approval threshold: interrupt for the owner. Approved quotes become a proposal and hand off to F8. A rejection records the reason and hands off to F13.

**F8 Quote delivery, acceptance, deposit** — `f8_quote_delivery_acceptance_deposit`. Send the link on the preferred channel with a 14-day expiry, after consent. Chases at 48 hours, day 5, and day 9. Acceptance captures e-sign and the terms acknowledgement. The terms text is a placeholder until counsel supplies it. A required deposit is a payment link through `PaymentsPort`. Three payment failures go to F22. Paid (or no deposit required) creates the job and hands off to F9. An objection either revises in F7, if it stays inside the floor, or closes lost.

**F9 Job dispatch** — `f9_job_dispatch_and_scheduling`. Create the job card and check materials. Missing parts: the ops manager orders them and the job waits. Match a technician by skill, area, and availability. No match: widen the window or offer overtime or a subcontractor. An emergency preempts the lowest-priority slot and notifies the displaced customer. Book the visit and send the ETA. If the technician is more than 15 minutes late, tell the customer and offer a new time through F5.

**F10 Job completion and invoice** — `f10_job_completion_and_invoice`. Checklist, photos, and sign-off. Extra work becomes a change order from the catalog and needs the customer's yes. The invoice credits the deposit. The server computes tax from tenant config. A balance due goes to F11. Paid in full goes to F12.

**F11 Payment and collections** — `f11_payment_and_collections_dunning`. Record a successful payment and go to F12. A declined card retries on day 1, 3, and 5. Then reminders on day 3 and day 7, and a final notice on day 14. A dispute goes to F22. Above the write-off limit, the owner chooses collections or a plan. A small balance can be written off by the owner. The agent does not write off money by itself.

**F12 Review request and recovery** — `f12_review_request_and_recovery`. Private rating first. Consent still applies; with no SMS consent the ask goes by email if email is allowed. A rating of 4 or 5 gets the public review link. Below 4, the owner is alerted for a private recovery call within 4 hours. A low rating is never sent to a public site. Recovery then either closes or escalates to F22. A happy customer goes to F14.

**F13 Upsell, maintenance, recall, win-back** — `f13_upsell_maintenance_plan_recall_and_win_b`. If the service is plan-eligible, offer the plan. Acceptance creates the visit schedule and the recurring bill. A daily recall scan re-checks consent and sends three slots, or pauses the plan after three failed attempts. Win-back from a lost quote or a cancel lands here too. No plan: hand off to F14.

**F14 Referral loop** — `f14_referral_loop`. If the tenant's referral program is on, ask the happy customer for a referral. A shared referral creates a lead with a referrer code and re-enters F1. When that job is paid, a reward is issued only if the referrer is eligible (not the same person, not a duplicate). Reward copy that states legal terms waits for counsel; the mechanism can record a credit.

**F15 Marketing campaign loop** — `f15_marketing_campaign_loop`. Phase 2. The owner picks the offer and the budget cap. The campaign agent drafts assets. Nothing launches until the owner approves. A cap or a cost-per-lead limit pauses the spend. A weekly review joins spend, leads, bookings, and revenue. New leads still enter through F1.

**F16 Finance back office** — `f16_finance_back_office_books_payroll_tax_re`. Phase 2 for the full loop; the design is fixed now. Three lanes: reconcile books, preview payroll, and remind on filing dates. Agents prepare. A person submits payroll and files. Nothing is filed or paid without a human yes. Variance over 10 percent waits for the owner. Failures go to F22 or F23.

**F17 HR** — `f17_hr_hiring_onboarding_training_roster`. Phase 2. The HR agent drafts the post and the checklist. A person decides who to hire. Background-check consent is a placeholder until counsel supplies it. A passed 30-day review adds skills, areas, and hours to the roster that F9 already reads.

**F18 Tenant onboarding** — `f18_it_onboard_a_new_client_business_tenant`. Create the tenant and the owner user. Apply RLS and run the isolation test. A failure blocks go-live. Import profile, services, hours, area, and price book. Provision a mock number or record a forwarded number. Connect mock adapters and require their connection tests. Load knowledge and the vertical pack. A test call and a test text must pass. The owner signs off, and the go-live flag flips.

**F19 Consent, quiet hours, recording** — `f19_legal_and_compliance_consent_quiet_hours`. Every outbound SMS, email, or call enters this gate. No consent: block and log. Inside quiet hours: defer to the next allowed window. On the do-not-contact list: block. Voice: play the recording disclosure if one is configured; if the caller objects, stop recording and continue or transfer. Inbound STOP, UNSUBSCRIBE, or a do-not-contact request turns that channel off immediately, cancels queued sends, and confirms once. A deletion ask hands off to F20. Customer-facing legal sentences are the placeholders in section 15.

**F20 Data deletion or export** — `f20_legal_and_compliance_data_deletion_or_ex`. Log the request, start the clock, acknowledge within 24 hours. Verify identity first. A legal hold or a tax hold keeps the records the hold requires and deletes the rest; the basis is stored. Export is a secure link with a 7-day expiry. Deletion removes rows and files, redacts traces, and tombstones ids. The audit entry has no personal data. The 30-day clock is the clock drawn on the flow map; counsel still has to confirm it. The acknowledgement sentence is a placeholder.

**F21 Owner digest** — `f21_owner_daily_and_weekly_reporting`. Nightly at 18:00 tenant local time, and Monday at 07:00. Collect the counts and the exceptions. An urgent exception alerts the owner and a backup. No acknowledgement in 30 minutes escalates to F22. Otherwise write a 10-line digest: wins, risks, and the next three actions. Deliver through the channels the owner has verified. A reply that approves or declines a pending decision is applied by the supervisor and logged.

**F22 Human escalation** — `f22_human_escalation_and_handoff`. Any flow can hand off here. Set `handoff_state` so agents stop speaking. Write a context summary. Emergency or safety: priority 1 and the safety behavior in the agent playbook. A live call looks up the on-call rota and attempts a warm transfer with a short whisper. If nobody answers, take a message and open a callback task with an SLA clock. A text or web thread opens an inbox task and tells the customer a person will reply. Details are in [HANDOFF_AND_ESCALATION.md](../agents/HANDOFF_AND_ESCALATION.md).

**F23 Error, retry, dead-letter** — `f23_error_handling_retry_and_dead_letter`. Classify timeout, 4xx, 5xx, auth, or quota. Retryable errors back off 2s, 8s, and 30s on the same idempotency key, up to three times. Auth or config errors mark the adapter unhealthy and ask the tenant to reconnect. A validation error asks for a corrected input and returns to the calling flow. After three failures the job is dead-lettered and the customer hears a safe fallback. Booking, payment, and emergency failures also open F22.

### 8.5 Graph state

One state object per thread. The supervisor may add trusted fields. Specialists return updates. Reducers append traces, messages, and decision history. Everything else is last-write-wins.

- **Identity.** `tenant_id` (trusted, immutable for the thread), `thread_id`, channel, channel account, source, campaign, external id, locale, call id.
- **Contact.** Contact id, phone, email, name, whether the caller is verified, how, and whether they are returning.
- **Conversation.** Messages, `active_agent`, intent, summary, last decision, decision history.
- **Intake slots.** Service type, problem, urgency (`emergency`, `standard`, `routine`), location, service-area result, preferred window, access notes, photo refs.
- **Qualification.** Score 0–100, tier, named reasons, budget in cents, timeline, decision-maker flag.
- **Scheduling.** Options, proposed appointment, appointment id, status, technician candidates, conflict flag.
- **Quote.** Draft lines (sku and qty), priced total, margin, flags, status, deposit link.
- **Follow-up.** Plan, next touch, cadence, consent flags per channel.
- **Money and CRM.** CRM id, sync status, invoice id, payment status.
- **Control.** Approval status, human-review flag, escalation reason and target, `handoff_state` (`ai` or `human`), handoff command.
- **Guards.** Step, tool, mutation, clarification, and retry counters, budgets, validation errors, error code, failed step, retryable flag, workflow status.
- **Telemetry.** Durations, model name, cost in cents, trace id.

Specialist outputs are validated against a schema in `packages/contracts` before the supervisor accepts the handoff. A paragraph is not a handoff.

### 8.6 OpenAI Agents SDK and voice

The voice gateway owns the live audio.

- It greets, discloses recording only when a real disclosure is configured, and collects name, phone, address, problem, and time one at a time.
- It reads each detail back and waits for a yes.
- Keypad digits are the fallback for numbers.
- A consequential step is a delegate call: service area, emergency, booking change, price, payment, or "they asked for a person."
- The brain returns a structured result. The gateway speaks that result and does not add a price, a time, or a promise the result did not contain.
- Barge-in, transfer, and DTMF are gateway behaviors. The brain is told the outcome.
- The browser gets a short-lived session token from the API. The OpenAI key, when one exists, stays on the server.

The published JavaScript SDK (`RealtimeAgent`, chat-supervisor pattern) is the implementation when a key is present. The published Python SDK sits behind `ModelPort` for optional drafting. The home-services journey does not require a model to score, price, book, or decide consent.

### 8.7 Checkpoints, queues, retries

[ADR 0008](../adr/0008-conversation-state-and-checkpoints.md): relational tables are the business source of truth. The conversation row stores supervisor state. The LangGraph Postgres checkpointer stores the interrupt cursor. If they disagree, the row and the event log win.

[ADR 0007](../adr/0007-postgres-outbox-no-redis.md): `outbox` and `scheduled_work` are the queues. Claims use `SKIP LOCKED` with a per-tenant cap. Retries share an idempotency key. Three failures dead-letter. Customer-impacting dead letters also escalate.

F23 is the policy. The ports return a typed error (`timeout`, `rate_limited`, `unavailable`, `unauthorized`, `invalid`) so the classifier does not scrape exception text.

## 9. Frontend design

The staff desk is a Next.js App Router application in `apps/admin-web`, styled with Tailwind and shadcn/ui. Home is the Personal Assistant chat. The rest of the desk stays an operations tool for people running a trades company.

### 9.1 App structure

```text
app/(sign-in)/login
app/(desk)/layout          shell: nav, tenant, role, theme
app/(desk)/assistant       Home: Personal Assistant chat
app/(desk)/dashboard       Command Center
app/(desk)/agents          orb hub; fleets and engineers redirect here
app/(desk)/fleets          redirect to /agents
app/(desk)/engineers       redirect to /agents
app/(desk)/inbox
app/(desk)/pipeline
app/(desk)/workflows       redirect to /assistant; canvas code stays
app/(desk)/dispatch
app/(desk)/invoices
app/(desk)/reviews         redirect to /assistant
app/(desk)/onboarding
app/(desk)/settings
app/(desk)/feedback        Tell us what you think
app/pricing                public plans, no session and no desk shell
```

The browser talks to the Next.js app. Server-side route handlers proxy to the Python API so the session cookie stays on one origin. The proxy forwards request and response bodies as bytes (`features/desk-proxy/forward.ts`) so an assistant audio clip is not read as text. It only forwards `/health` and `/v1/*` (`features/desk-proxy/allowlist.ts`). Any other path, including `/docs`, returns 404 and is not sent upstream. The desk does not contain scoring, pricing, or consent rules. If a screen needs a decision, it calls the API. `GET /api/health` is the desk healthcheck. It returns 200 with `{ok, version}` and does not read the session.

### 9.2 Visual language

The desk is a dark graphite glass surface, with a light theme still available from the top bar on pages other than Home. The choice persists on the device; dark is the default. Status never relies on color alone: badges use outline, dashed, and solid fills plus a word.

- One token pair, `--bg` and `--fg` (plus `--muted` and `--card-rgb`), defined in `app/globals.css` and mapped in `tailwind.config.ts`. Dark: graphite `#1C1C1E` with white ink. Light: white with `#0A0A0A` ink. Cards are frosted glass (`backdrop-filter`, a hairline border). Headings may use an italic Fraunces accent. Motion is transform and opacity, and `prefers-reduced-motion` turns it off.
- Legacy names `paper`, `ink`, `copper`, `pine`, `card`, and `line` map onto the same pair, so screens that have not been rebuilt inherit both themes.
- Outfit for text and numbers. shadcn-style primitives (button, card, badge, sheet, tabs, dialog, dropdown, popover) live under `components/ui`. `rounded-2xl`, glassy surfaces, 150–250 ms transitions, and `prefers-reduced-motion` turns them off.
- Charts use the ink and muted tokens, not hues.
- The desk agent orbs are the exception. Each is a glowing disc with its own accent: cool blue for the Personal Assistant Agent and coral for Sales Follow-up. The phone receptionist is not a desk orb. They sit on the dark graphite desk. Status badges stay black and white.
- A left rail with a top bar on a wide screen. On a phone the rail becomes a scrolling nav row.

Empty states say what is missing and the one next action. Loading states are skeletons shaped like the final screen. Errors name what failed and offer a retry. They do not dump a stack trace.

Seed data and mock adapters use fictional companies and people only.

### 9.3 Screens

| Screen | Who | What they do |
|---|---|---|
| Login | All staff | Email and password on a branded North Crest page. Errors are plain sentences. The page does not show addresses, environment names, or ids. The company comes from the user, not a dropdown of other companies. |
| Pricing (`/pricing`) | Public, no session | Flat monthly plans: Starter $129, Growth $249, Pro $449, Enterprise from $899. Unlimited seats, month to month on the published prices, one-click export, and one legal entity with one A2P 10DLC brand. Create account goes to `/signup`. Enterprise and setup go to `/get-started`. The page does not take a card. A new account still starts on `pilot` until a paid tier is set. The route is outside `app/(desk)`, so `SessionProvider` does not mount. |
| Home (`/`) | Every signed-in desk role | The page after sign-in, and the Personal Assistant chat. Header shows the orb, the name, the status, and Tone. The ask bar is focused. Greeting, glance tiles (leads today, quotes out, owed), quick actions, and chips are the empty state and collapse as soon as a message is sent. A returning owner sees the latest thread. `/assistant` and `/agents/assistant/chat` redirect here. Owed stays hidden for roles that cannot see money. The chat itself is shown to owner, admin, dispatcher, technician, and platform admin. A live key uses ASSISTANT_MODEL. The placeholder name gpt-6-luna is sent to OpenAI as gpt-4.1-mini. Command Center stays in the nav. |
| Inbox | Dispatcher, owner | Live threads for calls and texts. Buttons to simulate an inbound call or SMS against the mock. A thread shows the customer side, the agent side, and a marker when the brain was asked to decide. |
| Pipeline | Dispatcher, owner | Kanban of jobs and quotes: new, qualified, quoted, awaiting approval, scheduled, in progress, paid, lost. Moving a card calls the API. |
| Sales | Owner, dispatcher | Lead board. Stage is New, Talked to, Quote sent, Won, or Lost. Quotes link to a lead. The job kanban stays on Pipeline. |
| Workflows | Owner, dispatcher, platform admin | Cancelled on 2026-12-15. The node canvas is not the product. The route still opens the old canvas until a cleanup pass. Owners use the agent orbs. See [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). The old screen was a full-height canvas for one tenant spec. It opens in monitor mode: steps are not draggable, connectable, or deletable, and pan and zoom stay on. Only a platform admin can turn on Edit. The latest run paints a traveling border on the running step, a check on a finished step, red on a failure, and amber while a step is waiting. No run means idle. Run demo writes a labeled demo run for that session tenant. Personal Assistant Agent and Sales Follow-up stay pinned above the list. The phone receptionist is not a pinned desk agent. A missing workflow is marked coming soon. Drag, tidy, and delete stay behind Edit. The start step cannot be deleted. An automatic send whose check is gone waits for approval. The spec is versioned. A stale save is rejected. Lead capture runs. Other steps can sit on a draft and cannot activate. Each step has its own autonomy. See [ADR 0025](../adr/0025-workflow-spec.md). |
| Dispatch | Owner, dispatcher, technician | Day, week, and month calendar. Technician jobs come from scheduled visits. Owners and dispatchers add team meetings and quarterly goals. A technician sees only visits linked to their login. |
| Invoices | Owner, dispatcher | Balances, the collections ladder (day 3, 7, 14), and a mock "record payment" for local development. |
| Reviews | Owner | Private ratings, public-link status, and the recovery queue. Low ratings are visually distinct and are not marked public. |
| Agents | Owner, dispatcher | The owner talks to the Personal Assistant on Home and to Sales at `/agents/sales-lead-follow-up/chat`. There is no Voice Receptionist orb or desk chat. Phone receptionist settings stay on Settings. Reviews has no chat. A department that is off stays off until an owner or admin presses Turn on. A send requires the owner to confirm, then the consent check. That writes a message row. It does not place a live SMS, email, or call. A missing grant writes a blocked row. |
| Onboarding | Owner | First-run setup for a company that has not finished or skipped it, then a checklist with a done or pending state and a button to the screen that finishes each step. Internal checks stay on that list for a platform admin only. See [ADR 0029](../adr/0029-client-first-run.md). |
| Settings | Owner | Hours, service area, quiet hours, catalog, approval threshold, margin floor, rate limits, vertical pack, consent and disclosure placeholders, users. Automation Schedule & Reminders saves the company time zone, briefing hours, appointment reminder offsets, and the 9:00 AM–7:00 PM send window. The dispatch calendar tab list, order, and default tab are saved here for the whole company. A dispatcher may save that layout too. |
| Feedback (`/feedback`) | Every signed-in desk role | “Tell us what you think.” Optional 1–5 score, optional category, required note. The person sees their earlier notes. The owner sees notes from the whole company. |
| Observability (`/observability`) | Platform admin | Deploy health, signup funnel and tier usage, SMS and reminder counts, and filterable structured logs. Company staff receive 403. |
| Agent metrics | Owner | Status, tasks, success and error rates, latency, cost, tokens, handoffs, escalations, last activity. Mocked behind the metrics read model until real telemetry is wired. |
| Fleet activity | Owner, dispatcher | The old fleet and engineer pages redirect to Agents. The same `agent_activity` rows feed the Agents hub. |
| Personal Assistant Agent | Owner, dispatcher | Home, and a chat sheet on the other desk pages. Replies use this tenant's fleet counts and money. Listen starts and stops the microphone. The assistant orb shows listening while recording and a glow while a reply plays. Settings has "Auto-activate assistant when the app opens", off by default. Technicians and platform admins do not see it. |

Technicians get a narrower desk: their own scheduled jobs on the dispatch calendar, the checklist, and time. They can open the calendar tabs the company turned on, and they cannot create meetings, edit goals, or change the tab layout. The API refuses those writes. The nav hides the Personal Assistant Agent from technicians and platform admins.

The inbox simulator is a first-class v1 feature. It is how Arnold demos the journey without SignalWire or Telnyx. It requires a staff session and is rate-limited per tenant.

### 9.4 Desk code structure

`apps/admin-web` is organized by feature: `features/metrics`, `features/fleet`, `features/session`, `features/shell`, `features/shared`, `features/assistant`, `features/agents-desk`, `features/dispatch`, `features/workflows`, `features/onboarding`. The agent mascot is `components/agent-orb`. It draws a static SVG from `public/agents` and animates with CSS only. Each feature holds its types, a port, adapters, pure view models, and components. The dispatch calendar is a custom day, week, and month grid in `features/dispatch`. It stays on the black-and-white tokens. See [ADR 0018](../adr/0018-dispatch-calendar.md).

The screens never call `fetch` directly except through a port adapter. Metrics, fleet, and session are read ports. The Personal Assistant Agent port also sends a chat turn:

| Port | Reads | API adapter source | Mock adapter |
|---|---|---|---|
| `MetricsPort` | KPIs with sparklines, task volume (24h, 7d, 30d), per-agent metrics and detail | `GET /v1/dashboard` | seeded series |
| `FleetFeedPort` | Fleet updates by sector and engineer updates | `GET /v1/dashboard` (`agent_activity` rows) | seeded rows |
| `SessionPort` | The user, their personal photo URL, and the tenants of this session | `GET /v1/me`, `GET /v1/settings` | two fictional tenants |
| `AssistantPort` | Status, per-agent threads, one chat turn, rename, delete, open next steps, the agent catalog | `/v1/assistant/...` | seeded Summit Peak threads |
| `VoicePort` | Whether speech is available, and one audio clip for an assistant reply | `GET` and `POST /v1/assistant/voice` | unavailable, so the browser speaks |
| `ListenPreferencePort` | Whether this user wants the assistant to listen when the desk opens | `GET` and `PUT /v1/assistant/listen` | off until this session turns it on |
| `DispatchPort` | The visible range of jobs, meetings, and goals, plus the company tab layout | `GET /v1/dispatch/calendar`, `GET` and `PUT /v1/dispatch/tabs`, `POST` and `PATCH` for meetings and goals | seeded Summit Peak visits, one huddle, one quarterly goal |
| `OnboardingPort` | Whether this company still needs first-run setup, the plain-language jobs, and the draft that finish creates | `GET /v1/onboarding`, `PUT /v1/onboarding/profile`, `PUT /v1/onboarding/choice`, `POST /v1/onboarding/finish`, `POST /v1/onboarding/skip`, `POST /v1/onboarding/reopen` | skipped, so the mock desk opens on Home |
| `GlancePort` | Leads today, quotes outstanding, and unpaid invoice balances for the home tiles | `GET /v1/dashboard` leads, `GET /v1/quotes`, `GET /v1/invoices` | fictional Summit Peak figures |
| `AgentHubPort` | Personality read and save, and the latest workflow run notes | `GET` and `PUT /v1/assistant/agents/{key}/personality`, `GET /v1/workflows` and `GET /v1/workflows/{id}/runs` | product defaults and one fictional lead-capture run |

`NEXT_PUBLIC_DESK_ADAPTER=mock` swaps in the seeded adapters. Anything else uses the API. Metrics and fleet still add no endpoints of their own. The Personal Assistant Agent calls `/v1/assistant`. The API has no history the metrics screen can read, so the API `MetricsPort` returns empty sparklines and buckets the latest 80 activity rows for the volume chart.

**Tenant rule.** The tenant is the session cookie on the proxy. Ports take no tenant argument. The tenant switcher lists only `SessionPort.getSession().tenants`, and `selectTenant` rejects an id outside that list. The API binds one tenant per session, so against the API the switcher is a label. Nothing reads a tenant from the URL, local storage, or a form field.

The 3D Flow Studio that an earlier branch built was removed by request. `GET /v1/studio` and `studio.py` remain in the backend, unused by the desk.

## 10. Data model and multi-tenancy

[ADR 0002](../adr/0002-shared-postgres-for-100-tenants.md) is the decision. This section is the shape.

### 10.1 Tenant binding

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant Tenancy
    participant DB

    Client->>API: Request. Cookie or webhook key id. Body may contain a tenant id.
    API->>API: Ignore tenant id on the body
    API->>Tenancy: Bind from session user or channel key
    Tenancy->>DB: Lookup trusted row
    alt no match
        Tenancy-->>API: Unknown
        API-->>Client: Reject. No agent runs.
    else match
        Tenancy->>DB: set_config app.tenant_id for this transaction
        API->>DB: Queries with RLS
    end
```

Staff requests use the session. Inbound phone uses the dialed number. Webhooks use the key id after the HMAC and timestamp check. The agent never selects a tenant.

### 10.2 Tables

Every table below except the pure platform functions carries `tenant_id`, a foreign key to `tenants`, an index that leads with `tenant_id`, and a forced row-level security policy. `tenants` itself is readable only for the session's own id.

| Table | Holds |
|---|---|
| `tenants` | Name, timezone, vertical pack, config JSON, go-live flag |
| `users` | Staff identity, role, password hash, session_version. Revision 0052 |
| `password_reset_tokens` | Hashed single-use reset tokens with expiry. Revision 0052. Forced RLS |
| `auth_rate_windows` | Login counters keyed by IP plus email, and by normalized email alone. Password-reset counters stay keyed by IP and email. Revision 0052. No tenant id; reached only through SECURITY DEFINER functions |
| `phone_numbers` | Dialed numbers that resolve a tenant |
| `channel_keys` | Form keys and webhook key ids, secret hash |
| `business_hours` | Weekly open hours |
| `service_areas` | Postal codes the tenant serves |
| `catalog_items` | SKU, `numeric(14,2)` price and cost, quantity bounds, full-text vector |
| `technicians` | Skills, areas, hours, active flag, and the staff user id when a technician login is linked |
| `contacts` | Name, phone, email. Unique external id per tenant |
| `leads` | Source, campaign, status, score, tier. Unique `(tenant_id, external_id)` |
| `conversations` | Thread, channel, workflow status, active flow, graph state |
| `messages` | Direction, channel, body |
| `appointments` | Technician, start, end, status. Exclusion constraint against overlaps |
| `jobs` | Status, priority, assignment |
| `quotes` | Status, `total_amount numeric(14,2)`, margin, review flag |
| `quote_lines` | SKU, quantity, unit price and cost copied at price time |
| `invoices` | `total_amount` and `balance_amount` as numeric, due date, status |
| `payments` | Amount, status, provider reference. No card number |
| `reviews` | Private rating, public link, recovery status |
| `consent_records` | Channel, granted or not, proof reference, time |
| `escalation_tasks` | Reason, target, priority, SLA due time, status |
| `outbox` | Topic, payload, idempotency key, status, attempts, available time |
| `scheduled_work` | Kind, run time, payload, idempotency key, status |
| `events`, `messages`, `metric_samples` | Partitioned by month on `created_at`, with a default partition. Events stay id-only in the payload. |
| `audit_log` | Actor, action, subject id. No contact columns |
| `knowledge_articles` | Tenant FAQ and notes used to build the snapshot |
| `deletion_requests` | Kind, status, clock start, due time |
| `referral_codes` | Referrer contact and code |
| `agent_activity` | Flow, node, short summary for the agents screen |
| `tenant_rate_windows` | Bucket, window start, hit count |
| `checkpoints` | LangGraph interrupt cursor, written by the checkpointer |
| `assistant_threads` | One staff user's chats. `agent_key` selects the agent (revision 0007). Revision 0008 indexes history by tenant, user, agent, and updated time, and limits a title to 80 characters. A soft delete hides the chat |
| `assistant_messages` | Owner, assistant, and tool lines. Partitioned by month. Audio is not stored |
| `assistant_memories` | Learned preferences. The table exists; the learning loop is a later phase |
| `assistant_suggestions` | Next steps from a chat turn. Approve and reject are a later phase |
| `assistant_listen_preferences` | Per staff user. `auto_activate` defaults to false. Revision 0004. Tenant id is `app_tenant()` |
| `team_meetings` | Title, place, notes, start, and end. Revision 0005 |
| `quarterly_goals` | Title, detail, year, quarter, status, and progress from 0 to 100. Revision 0005 |
| `assistant_department_access` | Which department agents a tenant has turned on. Revision 0007. Defaults to none. `assistant_threads.agent_key` is added in the same revision |
| `workflow_node_definitions` | F1–F23 catalog for one tenant. Revision 0009. Synced from the in-code registry. Forced RLS |
| `tenant_workflows` | A named graph. Status is draft, active, or inactive. Soft delete |
| `workflow_node_instances` | One F-node on a graph, with config and canvas position |
| `workflow_edges` | A directed edge between instance keys. The API rejects cycles and incompatible schemas |
| `workflow_runs` | One execution. Unique idempotency key per tenant. Status running, succeeded, failed, or dead_letter |
| `workflow_run_steps` | One attempt of one canvas node. Input, output, and error |
| `leads.assigned_user_id` | Owner assigned when F1 creates a lead. Revision 0009 |
| `workflow_step_settings` | Email, timeframe, delay, and notes for one diagram step on one tenant workflow. Revision 0010. Forced RLS |
| `workflow_spec_versions` | One saved `WorkflowSpec` per version, with a content hash. Revision 0012. Forced RLS. The canvas plan that read this row was cancelled on 2026-12-15. The table remains until cleanup |
| `client_onboarding` | One row per company: needed, completed, or skipped; confirmed name, city, and trade; the plain-language job id; the draft workflow id. Revision 0017. Forced RLS. The session tenant is `app_tenant()` |

`knowledge_articles`, `deletion_requests`, `referral_codes`, and `business_hours` are still specified for later revisions. Revision 0001 holds the operational tables above. Revision 0003 adds the four Personal Assistant Agent tables. Revision 0004 adds `assistant_listen_preferences`. Revision 0005 adds `team_meetings` and `quarterly_goals`, and `technicians.user_id`. Revision 0006 adds the governance tables: policy versions and documents, agent runs, decisions, verdicts, violations, banned terms, lessons, eval cases, tenant and agent controls, usage charges, owner alerts, and quarantine. Revision 0007 adds `agent_key` on threads and `assistant_department_access`. Revision 0008 adds the history index and the title length check. Revision 0009 adds the workflow tables and `leads.assigned_user_id`. Revision 0010 adds `workflow_step_settings`. Revision 0016 adds the sales stage on leads and a quote's link to its lead. Revision 0017 adds `client_onboarding`. Apply them in order through 0017.

Technician jobs on the dispatch calendar are `appointments` joined to `technicians`, plus the `jobs` row when `jobs.appointment_id` is set. A job with no visit time is not placed on the grid. Meetings and goals are their own tables. Which tabs appear, their order, and the default tab live in `tenants.config.dispatch_calendar`. That layout is per tenant: the dispatch board is one shared surface, so two dispatchers at the same company see the same tabs. A missing key shows jobs, then meetings, then goals, and opens on jobs. The external calendar port in section 11 is unchanged. This screen reads the product's own tables.

Config JSON on the tenant, merged over the vertical pack, holds quiet hours, score thresholds, margin floor, approval threshold, deposit rule, write-off limit, rate limits, emergency keywords, and whether the referral program is on. Those are data. Changing them is not a deploy.

The business snapshot compiled at session start is hours, services, staff, service area, policies, and the FAQ the agent is allowed to say. The agent does not query the catalog mid-sentence for a fact that belongs in the snapshot. Pricing still goes through `QuotePricer` at quote time so a stale snapshot cannot invent a price; the pricer reads the catalog row.

### 10.3 Scale behavior at 100+ tenants

- Indexes and the exclusion constraint keep the hot screens and the hold path honest as rows grow.
- The worker's per-tenant claim cap keeps one noisy tenant from taking the whole batch.
- Rate-limit windows are per tenant and per bucket (lead ingest, outbound SMS, simulator, delegate calls).
- Connection pools stay small and go through the Neon pooler.
- The in-process snapshot cache is keyed by tenant id and expires quickly so a settings change shows up on the next call.
- `events`, `messages`, and `metric_samples` are already partitioned by month ([ADR 0013](../adr/0013-postgres-system-of-record.md)). Add the next month's partition in an Alembic revision. The default partition keeps inserts working if that revision is late.
- Neon is the database host. AWS RDS or Aurora is the same migrations and a different URL.
- The voice gateway is stateless aside from the live socket, so extra call capacity later is another gateway instance in front of the same API. That is a scale path, not a domain split.

### 10.4 Deletion and personal data

F20 is the only deletion path. Event and audit payloads are designed so they still mean something after contact fields are removed: ids, statuses, and reasons. Recordings and proposal files go through `StoragePort`. The local mock may keep bytes in the database; the port treats them as blobs so a later object store does not rewrite the flows.

## 11. Integrations

All of these are ports. v1 implements the mock column. Agents cannot tell which column is wired, except that adapter health is visible in settings.

| Port | v1 mock | Later adapter the port allows |
|---|---|---|
| Telephony | Simulated calls, utterances, transfer, hangup, driven from the inbox and tests | SignalWire or Telnyx |
| SMS | Simulated inbound and outbound, delivery failure | SignalWire or Telnyx |
| Email | Recorded messages | A transactional email provider |
| Calendar | Slots, holds, conflicts | Google Calendar or Cal.com |
| Payments | Links, success, decline | Stripe |
| Accounting | Recorded journal intents | The bookkeeper's system |
| Knowledge | Snapshot articles and a missed-question list | Crawl and hybrid search (P1) |
| The rest (`Crm`, `Field`, `Catalog`, `Doc`, `Notify`, `Scheduler`, `Geo`, `Review`, `Ads`, `Social`, `Analytics`, `ATS`, `Audit`, `Storage`, `Trace`, `Consent`, `Payroll`) | In-memory or Postgres fakes that record every call | The real system, one at a time |
| `ModelPort` (Personal Assistant Agent) | `MockModelAdapter` when `OPENAI_API_KEY` is empty. Replies quote fleet rows | `OpenAIModelAdapter`, Responses API, model from `ASSISTANT_MODEL` (default `gpt-6-luna`) |
| `VoiceSynthesizer` (Personal Assistant Agent) | `UnavailableSynthesizer` when `ELEVENLABS_API_KEY` is empty. The desk uses browser speech | `ElevenLabsSynthesizer`, streaming text-to-speech, model from `ELEVENLABS_MODEL_ID` (default `eleven_multilingual_v2`), one catalog voice (default Hailey) |
| Phone receptionist speech | SignalWire `<Say voice="Polly.Joanna">` when the key, `PUBLIC_BASE_URL`, or `SIGNALWIRE_SIGNING_KEY` is missing, or ElevenLabs errors | Same `ElevenLabsSynthesizer` and Hailey voice. `<Play>` of a ten-minute HMAC URL. Process-local cache keyed by voice id and text hash. Not the assistant budget |
| `SttPort`, `LlmPort`, `TtsPort`, `CallControlPort` | `LlmPort` has `OpenAIVoiceLlm` for the benchmark. `SttPort` has `DeepgramFluxStt`. `CallControlPort` has `SignalWireLiveTransfer` for conversation-core dial, off by default. TTS has no live adapter yet | Later streaming adapters, one stage at a time. Live calls still use Gather |

`CrmPort` in v1 is the product's own tables. There is no second CRM to sync. The port exists so a future field-service CRM can be added without rewriting F1.

Webhook verification is HMAC of the timestamp plus the raw body, with a clock skew window. The test uses the raw bytes. A rewritten JSON body is not a valid test.

Consent sits in front of Telephony, SMS, and Email. The mock records a blocked send as a result, not as a thrown surprise.

## 12. Security, auth, and roles

[ADR 0005](../adr/0005-tenant-from-trusted-session.md) and [ADR 0010](../adr/0010-staff-sessions-and-roles.md).

- Staff passwords are hashed. Sessions are httpOnly cookies. The cookie is `Secure` when `NORTHCREST_ENV=production` or the request is HTTPS, including `X-Forwarded-Proto: https` behind the desk or Railway proxy. Local plain HTTP keeps `Secure` off. Logout clears the cookie with the same flags. Failed sign-in, forgot-password, reset-password, and desk feedback submissions are rate limited and answer `429` with `Retry-After`. Login failures count against both the client IP plus email and the normalized email alone, so rotating proxy addresses cannot skip the cap. On staging and production the API takes the client IP from Railway's `X-Real-IP`. It does not key buckets on a client-supplied `X-Forwarded-For`. The staff desk proxy keeps the cookie first-party, forwards `X-Real-IP`, `X-Forwarded-For` and `X-Forwarded-Proto`, and refuses any path other than `/health` and `/v1/*`. Public form, pay, unsubscribe, webhook, mail OAuth callback, connector OAuth callback, and bank-feed callback paths on the desk host are forwarded separately and do not open the staff API.
- Forgot password (`POST /v1/auth/forgot-password`, desk `/forgot-password`) always returns the same sentence whether or not the email is on file. A random token is emailed when SMTP is set; only its SHA-256 hash is stored (`password_reset_tokens`, migration 0052) with a 45-minute expiry and single use. `POST /v1/auth/reset-password` (desk `/reset-password`) checks the password rules, writes a new scrypt hash, marks the token used, invalidates other open reset tokens for that user, and bumps `users.session_version` so existing cookies stop working. Instant self-signup is `POST /v1/auth/signup` (desk `/signup`): it creates a company and owner, sets the session cookie, and lands the owner in the new workspace. `/get-started` stays an admin-reviewed application, with a link to create an account now. See [ADR 0032](../adr/0032-instant-self-signup.md).
- `GET /health` on the API and `GET /api/health` on the desk return `{ok, version}`. They do not name the host, the database, or a provider.
- `/docs`, `/redoc`, and `/openapi.json` are unmounted unless `ENABLE_API_DOCS` is true and `NORTHCREST_ENV` is `local`, `dev`, or `development`. The setting defaults to false. When docs are off, `docs_url`, `redoc_url`, and `openapi_url` are `None`.
- Roles are owner, admin, dispatcher, technician, and platform admin. The API checks the role on every route through `StaffPolicy` in `packages/team`. Unknown roles are denied. See [ADR 0030](../adr/0030-team-member-access.md). The platform admin is the only role that can enable or disable F2–F23 for a tenant, including a tenant other than the one on the session. That account is seeded as `admin@test.com` on the North Crest tenant. Its password is `PLATFORM_ADMIN_PASSWORD` and is not written in the repository. The desk cannot grant the role, and the sign-in fields stay empty.
- An owner invites a person by email. The link is single-use and expires in seven days. Creating the invite writes the outbox row, returns `accept_url` to the Team screen, and sends the invite over SMTP when `EMAIL_*` is set. Accepting it sets a password and opens the same company. Admin can manage leads and the schedule and cannot open money records or change the team. A technician sees assigned jobs and can update job status. The last owner cannot be removed or demoted. The company id still comes from the user row, re-read on each request.
- The Personal Assistant Agent: owner and dispatcher may chat and read. The owner will decide suggestions and memory in a later phase. Technician and platform admin receive 403. See [ADR 0015](../adr/0015-personal-assistant-agent.md).
- Dispatch calendar: owner and dispatcher create and edit meetings and goals, and save the company tab layout. A technician reads the tabs the company turned on and sees only appointments linked to their user. A platform admin can read the tenant they are bound to and cannot change the board. See [ADR 0018](../adr/0018-dispatch-calendar.md).
- Sales calendar: the owner and the dispatcher open Calendar on Sales and see the same appointment rows Dispatch shows, with the contact, company-zone time, job type, and technician. `GET /v1/sales/calendar` checks Sales access, then `DispatchCalendar.appointments`. A technician, an admin, and a platform admin still cannot open Sales. See [ADR 0038](../adr/0038-sales-calendar.md).
- Callers are not staff users. Changing a booking requires two verification facts and two tries, then a person if that fails.
- Webhooks are signed. Replay outside the timestamp window fails.
- Logs and events are redacted. Phone numbers in logs are masked. Prompts and traces do not store secrets or raw payment data.
- The OpenAI key, the ElevenLabs key, the session secret, and `DATABASE_URL_PLATFORM` are environment variables. `.env.example` names the local ones. The repo does not hold production values. The voice route returns audio or `available: false`. It does not return the key.
- Outside `NORTHCREST_ENV=local`, a missing `DATABASE_URL_PLATFORM` stops API startup. There is no localhost fallback. The platform role password is rotated with `ALTER ROLE` outside of git. See [infra/deploy/README.md](../../infra/deploy/README.md).
- Recording stays off until a disclosure string is configured. The placeholder is not a disclosure.
- Platform admins create tenants through an audited function. They do not browse every tenant's inbox in v1.
- Prompt injection in a customer message, a webhook, or a knowledge article is untrusted data. It cannot change the tenant, the role, the price, or the constitution. See the agent playbook.

## 13. Observability

- Every turn has a trace id. Spans carry tenant id, thread id, flow, and node. They do not carry message bodies.
- Cost counters per tenant: model cents, mock "sends", and later real SMS and voice minutes. The dashboard can show the tenant their own counts.
- The worker exports outbox age, dead-letter count, and claim lag.
- Adapter health is a flag the tenant can see in settings when an auth error pauses a port.
- Replay datasets for the eval package are scripted fixtures, not production transcripts, until there is a redaction story Arnold has accepted.
- Logs go to the host's log drain later. Locally they go to stdout as structured lines.

If we cannot see why a call failed to book, we cannot run a 24/7 answering product. The trace, the event row, and the escalation task are the three places an operator looks.

## 14. Testing strategy

Tests land with the behavior, once Arnold approves the build. The design of the suite:

| Layer | What it proves |
|---|---|
| Unit | `LeadScorer`, `QuotePricer`, `ConsentGate`, quiet hours, webhook HMAC, rate limit, `LoopGuard`, and every decision label on every flow |
| Contract | Each port's mock satisfies the contract a future vendor adapter must satisfy |
| Flow replay | One scripted journey per flow for the happy path and for one failure or escalation branch, using mocks |
| Integration | Two tenants, same phone and same name, zero cross reads. Concurrent holds, one winner. Outbox idempotency. Webhook on raw bytes. Tenant id in the body ignored |
| Consent | No outbound SMS, email, or call without a gate pass. STOP stops all queued sends |
| Quote safety | Unknown SKU blocked. Server price matches the catalog. Over-threshold quote waits for the owner |
| Authorization | A technician token cannot approve a quote or read another role's data |
| Desk | Sign-in, simulated SMS in the inbox, quote approval, dispatch renders the seeded day |
| Conversation rubric | The grader in [EVALUATION.md](../agents/EVALUATION.md) |

Python: pytest, ruff, pyright. TypeScript: Biome and `tsc`. CI runs pytest and Vitest, builds the API image, and imports `northcrest_api.main` inside it. CI has no paid keys. Postgres in CI is the integration target.

A status-machine test lists illegal edges and expects a refusal. A money test uses cent integers. A tenant test always seeds two tenants.

## 15. Compliance placeholders

These strings are not policy. They must not be shown to a customer as if they were. The settings screen shows them as unset, with the marker below. Recording stays disabled while the disclosure is unset. Outbound copy that would need a legal sentence is blocked or replaced with a plain operational line that does not claim a right, a fee, or a law.

Standard marker, used wherever a sentence is missing:

> [PLACEHOLDER — Arnold Morales or counsel must supply this wording before it is shown to a customer. This is not legal text.]

Slots that use the marker:

- Recording disclosure
- SMS and email consent language
- Quiet-hours explanation to a customer
- Terms acknowledgement on a quote
- No-show or cancellation fee language
- Deposit terms
- Deletion and export acknowledgement
- Background-check consent for hiring
- Referral reward terms

The clocks drawn on the flows (60-second first reply, T-24h reminder, 14-day quote expiry, 30-minute urgent ack, 24-hour deletion ack, 30-day deletion clock) are product timers from the flow map. Counsel still confirms which of them are legal deadlines. Until then they are operational targets, not legal claims.

## 16. Cost

The running budget is about $100–$300 a month.

- A small Neon database plus one budget VM (or a few Railway services) running the compose file fits that band while vendors are mocked. See [ADR 0011](../adr/0011-budget-vms-aws-later.md).
- The expensive meters later are voice minutes, SMS, and model tokens. v1 spends none of those unless Arnold puts in a key.
- The speed-to-lead path does not call a model, which keeps a lead burst from a token spike.
- Per-tenant rate limits and a configurable cap on simulator and, later, real outbound volume are how one tenant cannot run up the whole bill.
- Recording stays off until disclosure exists, which also avoids storing audio nobody can yet explain.
- No Redis and no per-tenant database keeps the floor of the bill predictable.

Before a real telephony vendor is turned on, Arnold should set a monthly minute and SMS cap per tenant. That number is an open question, not a default hidden in code.

## 17. Deployment targets

Not deployed. Not provisioned. No live project ids in this pull request.

When a later change does deploy, the intended layout is:

- One budget VM or a few Railway services running `docker-compose.yml`: API, worker, voice gateway, desk, and one container per agent.
- Neon Postgres, pooler for the app, direct connection for Alembic. RDS or Aurora later is a URL change ([ADR 0013](../adr/0013-postgres-system-of-record.md)).
- AWS ECS, EC2, or Firecracker only as a replacement `AgentRuntime` ([ADR 0012](../adr/0012-agent-runtime-port.md)).
- Secrets in the host environment. `DATABASE_URL_PLATFORM` is set per environment in Railway variables. There is no localhost fallback.
- The API image command is `infra/docker/start-api.sh`. It runs `alembic upgrade head`, then seed, then uvicorn on `0.0.0.0` and `PORT` (8000 when `PORT` is unset).
- Health checks: API `GET /health` (Railway healthcheck path), desk `GET /api/health` (no auth). The desk proxy allowlist also forwards `/api/backend/health` to the API `/health`. The voice gateway keeps `GET /health`.
- Railway metric alerts need the Pro plan. That upgrade is deferred. The note is in [infra/deploy/README.md](../../infra/deploy/README.md).
- The prepared notes are in [infra/deploy/README.md](../../infra/deploy/README.md). Nothing is deployed from this branch.

The filesystem on those hosts is ephemeral. Durable blobs go through `StoragePort`.

## 18. What the first build includes, after approval

In order, once Arnold says the design is accepted:

1. Monorepo skeleton, contracts, tenancy, database with RLS and the isolation test, ports and mocks, CI.
2. Supervisor, guards, human interrupt, F1, F2, F4, and onboarding enough to create a tenant.
3. F5–F8, including the no-double-booking constraint, server-side pricing, and the outbox.
4. The staff desk, all screens in section 9, on mocks and seed data.
5. F3 against the mock voice gateway, F9–F14, with F19, F22, and F23 already in the path.
6. F18's wizard completed, then F20 and F21. F15–F17 stay specified and unwired until the core is in daily use.

Each slice keeps the tests in section 14 green for the flows it touches. Breadth waits.

Home services is the only vertical pack in that build. Other industries are additional YAML packs later. They do not get new graphs.

## 19. Licensing

This design copies no third-party source. When the build starts, MIT, Apache-2.0, and BSD code may be reused only with the copyright header kept and an entry in `THIRD_PARTY_NOTICES.md` (repository, URL, license, files, commit). GPL, AGPL, and unlicensed material stays clean-room: behavior from the written feature description, not from those files. Published LangGraph and OpenAI Agents SDK packages are dependencies, pinned, not copied into the tree.

## 20. Architecture decision records

| ADR | Decision |
|---|---|
| [0001](../adr/0001-modular-monolith.md) | Modular monolith, thin voice edge |
| [0002](../adr/0002-shared-postgres-for-100-tenants.md) | One Postgres database, RLS, shaped for 100+ tenants |
| [0003](../adr/0003-ports-and-mock-telephony.md) | Ports and mocks; telephony and SMS mocked |
| [0004](../adr/0004-langgraph-brain-and-voice-gateway.md) | LangGraph brain, OpenAI Agents SDK voice |
| [0005](../adr/0005-tenant-from-trusted-session.md) | Tenant id only from a trusted fact |
| [0006](../adr/0006-server-side-catalog-pricing.md) | Server prices quotes; agent picks SKU and quantity |
| [0007](../adr/0007-postgres-outbox-no-redis.md) | Postgres queues; no Redis in v1 |
| [0008](../adr/0008-conversation-state-and-checkpoints.md) | Tables win; checkpoints resume interrupts |
| [0009](../adr/0009-hosting-targets-not-deployed.md) | Earlier host note. Superseded for the default path by 0011 |
| [0010](../adr/0010-staff-sessions-and-roles.md) | Staff sessions and four roles |
| [0011](../adr/0011-budget-vms-aws-later.md) | Budget VMs now, AWS as a later adapter |
| [0012](../adr/0012-agent-runtime-port.md) | One container per agent behind a port |
| [0013](../adr/0013-postgres-system-of-record.md) | Alembic, numeric money, RLS, search, partitions |
| [0014](../adr/0014-accepted-safe-defaults.md) | Recording off, quiet hours, mock phone, hidden technician money, legal placeholders |
| [0015](../adr/0015-personal-assistant-agent.md) | Personal Assistant Agent: mock or `gpt-6-luna`, owner desk chat, read-only tools |
| [0016](../adr/0016-assistant-elevenlabs-voice.md) | ElevenLabs speech for assistant replies, browser fallback, one-voice catalog |
| [0017](../adr/0017-assistant-listen.md) | Browser speech recognition, per-user auto-activate, mic phaser |
| [0018](../adr/0018-dispatch-calendar.md) | Dispatch calendar: jobs, meetings, quarterly goals, tenant tab layout |
| [0019](../adr/0019-agent-self-governance.md) | Shared policy, verifier, threat screen, retraction, kill switch, cost cap |
| [0020](../adr/0020-agents-tab.md) | Agents tab, department catalog, per-agent chat |
| [0021](../adr/0021-agent-chat-history.md) | Nested department folders and per-agent chat history |
| [0022](../adr/0022-suggestion-chips-and-spoken-replies.md) | Suggestion chips, delete confirmation, spoken replies on the Agents tab |
| [0023](../adr/0023-langgraph-workflow-nodes.md) | Superseded/Cancelled 2026-12-15. F1–F23 node canvas. Too complex for owners |
| [0024](../adr/0024-workflow-module-entitlements.md) | Superseded/Cancelled 2026-12-15 with the node canvas |
| [0025](../adr/0025-workflow-spec.md) | Superseded/Cancelled 2026-12-15. Versioned WorkflowSpec for the canvas |
| [0026](../adr/0026-agent-harness-placement.md) | Proposed. One harness library in the API image, and a module per flow. Most of F1–F23 stay scripts. |
| [0027](../adr/0027-personal-assistant-agent-expansion.md) | Proposed. Personal Assistant stays suggest-only. No merge until Arnold approves. |
| [0028](../adr/0028-sales-crm-import-and-spend.md) | Proposed. Sales CRM, operator import, and marketing spend. An imported contact is not contacted until that channel has a recorded grant. |
| [0029](../adr/0029-client-first-run.md) | Sign-in and setup questions stay. The ending that opens a canvas draft was cancelled on 2026-12-15. |
| [0030](../adr/0030-team-member-access.md) | Fixed Owner, Admin, and Technician roles on the user row. Invites are single-use outbox mail. |
| [0033](../adr/0033-plan-entitlements.md) | Plan tiers, feature flags, and Stripe subscription sync |
| [0034](../adr/0034-automation-schedule-and-send-window.md) | Per-company briefing hours, reminder offsets, and a 9:00–19:00 send window |
| [0035](../adr/0035-team-channels-and-sms-fallback.md) | Department channels, job threads, and teammate SMS fallback |
| [0036](../adr/0036-platform-observability.md) | Platform-admin observability dashboard, structured logs, and retention |
| [0038](../adr/0038-sales-calendar.md) | Sales calendar reads the same appointments as Dispatch |
| [0042](../adr/0042-stripe-idempotency-keys.md) | Stripe create calls reuse a stable Idempotency-Key |
| [0043](../adr/0043-stripe-webhook-crash-recovery.md) | Stripe webhook events stay retryable until handling finishes |
| [0044](../adr/0044-invoice-checkout-reuse.md) | One open Checkout Session per unpaid invoice |
| [0045](../adr/0045-subscription-checkout-reuse.md) | One open subscription Checkout Session per company |
| [0046](../adr/0046-receptionist-conversation-core.md) | Code-owned phone receptionist states, slots, and guards. Live Gather calls unchanged |
| [0047](../adr/0047-receptionist-tool-contract-and-transfer.md) | Receptionist tool contract and shared transfer control. Live Gather calls unchanged |
| [0048](../adr/0048-deepgram-flux-stt.md) | Deepgram Flux speech-to-text adapter. Live Gather calls unchanged |
| [0049](../adr/0049-receptionist-code-owned-facts.md) | Code answers hours, visit fees, and service areas from company settings |
| [0050](../adr/0050-receptionist-anthropic-benchmark.md) | Anthropic models in the receptionist benchmark. Live calls unchanged |
| [0051](../adr/0051-receptionist-tool-call-verifier.md) | Deterministic receptionist tool-call verifier. Live Gather calls unchanged |
| [0052](../adr/0052-receptionist-transfer-outcome.md) | Transfer hold-before-dial, honest failed-save outcome, and emergency escalation. Live Gather calls unchanged |
| [0053](../adr/0053-receptionist-live-transfer.md) | SignalWire live transfer behind ports, off by default. Live Gather calls unchanged |
| [0054](../adr/0054-receptionist-person-label.md) | Same-call person-needed label. Live calls unchanged |
| [0055](../adr/0055-receptionist-person-embeddings.md) | In-memory sentence match for a caller who needs a person. Live calls unchanged |
| [0057](../adr/0057-receptionist-smoke-emergency.md) | Code treats reported smoke as a receptionist emergency. Live Gather calls unchanged |

## 21. Agent governing documents

| Document | Governs |
|---|---|
| [Constitution](../agents/CONSTITUTION.md) | Priorities and hard limits for every agent |
| [Charters](../agents/charters/supervisor.md) | One file per agent and for human roles |
| [Communication](../agents/COMMUNICATION.md) | Customer voice, SMS, email, and internal messages |
| [Handoff and escalation](../agents/HANDOFF_AND_ESCALATION.md) | When a person takes over, and the clocks |
| [Conditional behavior](../agents/CONDITIONAL_BEHAVIOR.md) | What to do under the awkward conditions |
| [Guardrails](../agents/GUARDRAILS.md) | Safety checks before a side effect |
| [Errors and retries](../agents/ERRORS_AND_RETRIES.md) | Failure, backoff, fallback |
| [Memory and context](../agents/MEMORY_AND_CONTEXT.md) | What may be remembered, and for how long |
| [Evaluation](../agents/EVALUATION.md) | How a conversation is graded |
| [Personas and avatars](../requirements/agent-personas-and-avatars.md) | Proposed. Personality per tenant, and the glowing-orb avatar Arnold chose on 2026-12-15. It does not override the constitution. |

## 22. Open questions for Arnold

The safe defaults are now config, recorded in [ADR 0014](../adr/0014-accepted-safe-defaults.md): recording off, quiet hours 21:00–08:00, mocked telephony with zero spend, technicians do not see invoice totals, and legal sentences stay marked placeholders.

Still open, because they change a contract or a language pack:

1. Formal uptime numbers.
2. Numeric targets for speed-to-lead, missed calls, and jobs booked.
3. Whether counsel accepts the 30-day deletion clock.
4. Spanish (or another language) in v1 or later.
5. Which real telephony vendor and calendar to add when mocks are replaced.
6. Whether a North Crest platform admin should ever browse another tenant's customers. The build does not allow that.

## Reply style: casual tone, no divider lines

Every assistant and agent reply gets one extra system line (`STYLE_RULE`, which opens with `TONE_RULE`: casually professional, plain words, contractions, no filler openers, no emojis; in `packages/assistant/northcrest_assistant/plain_text.py`) asking the model not to separate paragraphs with divider lines (`---`, `———`, `⸻`, `***`). Dashes inside sentences are fine. As a backstop, `strip_dividers_stream` drops any line that is only a rule while the reply streams, so the screen and the saved message both stay clean. Messages saved before this change are not rewritten.

## Chat that does several jobs, Home cards, forms and email marketing

- **Assistant tools** (`nova_tools.py`, `tools.py`, `write_tools.py`): `email_me` sends plain text to the signed-in owner's own address over `SmtpMailer` (policy level 3, `owner_request`; nothing goes to anyone else without a confirm card), `set_revenue_goal` saves the monthly goal, and the read tools `upcoming_schedule`, `revenue_snapshot` and `find_person` answer from the company's own records. `create_lead` runs as soon as the owner gives a name; phone, email, company, budget and ZIP stay optional, and an existing name reuses that contact. The live chat path keeps the phone and email from the owner's message so those fields are saved on the contact. When several live contacts share the name, the one with an email or phone is kept, then the earliest created. A reused contact that is missing email or phone is filled from the new lead. The tool loop allows 7 rounds, and the chat rules tell the model to do every job in one request and finish with a short recap. If mail is not set up, `email_me` returns `sent: false` with the reason and the model says so. Save tools follow `StaffPolicy`: the owner gets every save tool; an admin or dispatcher gets the lead and schedule tools their desk role already allows; a technician is told in plain English that this role cannot save from chat. Lead, task, and meeting saves run as soon as the owner asks, including when the same turn also names a refused action. A draft invoice waits for Yes / No / Other in the chat, and a compound invoice request still runs the reads the owner asked for first. Always-refused actions (`change_price`, `offer_discount`, `issue_refund`, `sign_contract`, `delete_record`) are refused once, including plural, phonetic, and misspelled wording, blocked if a tool is ever called, and stripped from next-step suggestions. The loop also reads inbox, customers, and callbacks when asked. Each read tool and an unrequested quote run at most once per turn, even if the arguments change. Step labels stay short and structured; raw model sentences are not shown. Yes / No / Other appear only for a binary confirmation. The faint steps log sits on the right of each reply and stays after the turn finishes, including refusals and read sweeps. Email checks accept `.com`, `.example`, subdomains, and `+` tags. Count rows stay plain integers; only money rows get a dollar sign. Next-step suggestions use only the current turn.
- **Home overview** (`GET /v1/home/overview`, `PUT /v1/home/revenue-goal`): the goal lives in `tenants.config.revenue_goal_monthly`. Owners get revenue, sales and percent of goal; admins, dispatchers and platform admins get the same cards except money; technicians are refused.
- **Forms and marketing** (migration 0040, `marketing_routes.py`, `marketing_store.py`, `northcrest_sales/marketing.py`): tables `lead_forms`, `marketing_subscribers`, `email_campaigns`, `campaign_sends`, all tenant-isolated. A visitor opens `GET /v1/f/{token}` with no session; the SECURITY DEFINER function `app_resolve_form` returns ids only. Submissions go through the same lead writer as chat, with a honeypot field, a 16 KB body cap and 300 leads per form per day. Subscribers have a private token for `GET/POST /v1/unsubscribe/{token}` (`app_resolve_unsubscribe`). Campaigns send to subscribed people not yet in `campaign_sends`, 100 per press, each message with the company name, `tenants.config.mailing_address`, and an unsubscribe link; with no address or no mail server nothing is sent. A campaign test uses a real subscriber token for the owner's address so the unsubscribe page works end to end. Marketing and forms are owner only. Consent and legal footer wording beyond this stays a marked placeholder.

## Model usage (cost per chat turn)

Migration 0041 adds `model_usage`: one row per call to the language model with the turn id, thread id, kind (`reply` or `followups`), model name and prompt and completion token counts. No message text is stored. `OpenAITokenStream` asks OpenAI for usage on each streamed call (`stream_options.include_usage`), `AssistantService` starts a new turn id before each live reply, and the next-step suggestions tag themselves `followups`. A failing counter is logged and never touches the reply. The owner reads `GET /v1/insights/model-usage?days=7` (totals, per-turn averages, by kind, per day), shown on the Insights page. Averages are measured, not estimated; with no turns they are `null`.

## Data export (the company owns its data)

`GET /v1/insights/export` (owner only; others get 403) returns one ZIP of CSV files. `PostgresDataExport` reads a fixed list of tables through the company's own connection, so row-level security limits every row to the signed-in company. Columns named like `tenant_id`, `token`, `secret`, `embedding` or `*_hash` are never written, and deleted rows are skipped. Cells that start with `=`, `+`, `-` or `@` get a leading quote so a spreadsheet cannot run them as formulas. Each download writes an `export_data` row to the action ledger. The Settings page links to it ("Download my data"). This is the base for the SaaS promise that data belongs to the customer; the retention and deletion wording stays a placeholder for counsel.

## Telephony provider: SignalWire

SignalWire replaces Twilio as the texting and voice provider. It speaks the same Twilio-compatible API and TwiML-style call scripts, so the adapter (`signalwire_sms.py`) and the receptionist script changed in name and address only. Texts go to `https://<space>.signalwire.com/api/laml/2010-04-01/Accounts/<project id>/Messages.json` with the project ID and API token (HTTP Basic). The space name is checked to end in `signalwire.com` so keys never go to another host. Public webhooks live under `/v1/webhooks/signalwire/` (`sms`, `status`, `voice`, `voice/turn`, `voice/dial`, `voice/status`) and must carry an `X-SignalWire-Signature` header: HMAC-SHA1 of the public URL plus the sorted form fields, keyed with the project's signing key (`SIGNALWIRE_SIGNING_KEY`). There is no messaging-service setting. A company can get a number in Settings, Phone & SMS, or type an existing sending number on the Texting tab. Older notes in this file and in ADR 0003 that name Twilio describe the earlier plan. Not yet exercised against a real SignalWire account.

## Self-serve texting numbers (migration 0062)

`tenant_sms_onboarding` holds one row per company: number type (`local` or `toll_free`), preferred area code, provisioned E.164 number, SignalWire number SID, legal business profile, `ein_last4`, sealed `ein_sealed` (`CONNECTOR_SECRET` via `northcrest_core/sealed.py`), hosted `opt_in_slug`, and registration status (`not_started`, `draft`, `number_provisioned`, `submitted`, `in_review`, `approved`, `rejected`). Row-level security is forced. The raw EIN is never returned by any route and is left out of data export. `GET /v1/settings/texting/onboarding`, `GET /v1/settings/texting/numbers/available`, and `POST /v1/settings/texting/onboarding` are tenant-scoped from the session. Search and purchase go through `NumberProvisioningPort`. Paid SignalWire buys run only when `SIGNALWIRE_LIVE_PROVISIONING=1`; otherwise a dry-run adapter returns simulated inventory and a fake SID. Purchase sets `SmsUrl`, `VoiceUrl`, and `StatusCallback` to `{PUBLIC_BASE_URL}/v1/webhooks/signalwire/sms`, `/voice`, and `/status`, then writes the number into `texting_settings.from_number`. `ComplianceRegistrationPort` builds the A2P 10DLC or toll-free payload, including the hosted policy URL `{PUBLIC_BASE_URL}/sms-policy/{slug}`. Live 10DLC uses SignalWire Campaign Registry; toll-free verification has no public SignalWire API, so the payload is recorded as submitted and a platform admin can override status at `/v1/platform/sms-onboarding`. `GET /v1/sms-policy/{slug}` is public through `app_resolve_sms_policy` and never includes the EIN. The Desk page `/sms-policy/[slug]` shows the business contact, an unchecked consent box, "Reply STOP to opt out, HELP for help. Message and data rates may apply.", and "Mobile opt-in data will not be shared with third parties or affiliates for marketing or promotional purposes." That wording stays marked as a placeholder for Arnold or counsel.

## Team channels and SMS fallback

Migration `0060_team_channels` adds `team_channels`, `team_threads`, `team_messages`, `team_member_settings`, and `team_sms_thread_routes`. Row-level security is forced on each table. The app role can read and write them. It cannot delete messages. Only the route table allows delete, so a changed mobile number drops the old reply path. The company id is `app_tenant()` from the session.

`GET /v1/team/channels` ensures the four department channels (`sales`, `dispatch`, `field`, `billing`). An owner can add another with `POST /v1/team/channels`. Messages live on a thread whose `entity_type` is `channel`, `customer` (a contact id), or `job`. `MentionParser` resolves `@name`, `@handle` (the email before the @), `@role`, and `@sales`, `@dispatch`, `@field`, `@billing` with no model call. Department follows the role: technician is field, dispatcher is dispatch, admin is sales, owner is billing.

`PUT /v1/team/members/{id}/sms-fallback` stores a mobile number and `sms_fallback_enabled`. When a desk message mentions someone who has that flag and a number, `TeamSmsFallback` sends one short text through the existing SignalWire adapter (`MockSms` until the keys are set). It does not send when the texting from-number is empty, when the tenant's quiet hours contain the local time, or when `PilotUsage.claim_sms` hits the monthly cap. The reason is stored on `team_messages.sms_log` and written to the API log without the message body. A successful send upserts `team_sms_thread_routes` for that phone.

`POST /v1/webhooks/signalwire/sms` still checks the SignalWire signature and resolves the company from the dialed number. If the sender's phone has a route, `TeamInboundSms` appends the reply on that thread with `source` `sms` and returns before lead intake, so the reply is not a new customer or an `sms_messages` row. Routes sit under `/v1/team`, so the existing `teammates` feature flag gates them. The desk shows the channels on Teammates and the same thread on a customer row and a job card. A reply that arrived by text is badged "via SMS". A two-way Slack or Teams bridge is a later change. See [ADR 0035](../adr/0035-team-channels-and-sms-fallback.md).

## Platform observability (migration 0061)

The platform admin opens `/observability` on the desk. `GET /v1/admin/observability` uses the same `platform_admin` guard as `/quotas`, so a company owner receives 403. The payload has four blocks: health and deploy status, signup funnel and tier usage, SMS and appointment reminders, and structured logs.

`observability_events` stores API errors (`level`, `service`, `source`, `message`, `status_code`) and worker runs (`duration_ms`, `status`, `summary`). Forced RLS: the app and worker roles may insert, and only `northcrest_platform` may read. Messages are redacted before insert. Rows older than `OBSERVABILITY_RETENTION_DAYS` (default 21, clamped to 14–30) are deleted by `prune_observability_events`. The API middleware records HTTP 500s. The worker records reminder runs, briefing runs, and a webhook configuration check that stores env var names only.

Railway deploy status is fetched from the public GraphQL API when `RAILWAY_API_TOKEN` is set. With no token the field is `not_configured` and the rest of the payload still returns. The desk refreshes every 30 seconds while the tab is visible, pauses when `document.visibilityState` is `hidden`, and has a Refresh now button. See [ADR 0036](../adr/0036-platform-observability.md).

## Look and feel (Apple-style theme)

All colors come from CSS variables in `apps/admin-web/app/globals.css`; Tailwind names them `paper` (page), `ink` (text), `muted`, `line` and `accent`. Light mode follows Apple's grouped style: a light gray page (`242 242 247`) with white cards. Dark mode is a true black page with raised dark gray cards (`28 28 30`). There is one accent, system blue (`0 122 255` light, `10 132 255` dark), used for filled buttons, selected chips and tabs, the mic, the owner's chat bubble, goal bars and the focus ring. The error badge is red. The font is the system font stack (SF Pro on Apple devices), so no web font is downloaded. Cards use a hairline border and a soft shadow; translucent panels blur and saturate what is behind them. To retheme, change the variables, not the components. A filled primary control is `bg-accent text-white`.

Glass is the look of the whole app, as in PR 108: panels, cards and bubbles (`.glass`, `.glass-tile`, `.glass-card`, `.raised`, `.glass-bubble`) are translucent sheets over a fixed blue, purple, teal and warm glow on the page (`body::before`). Bubbles carry an extra shine and rim; yours is tinted with the accent. With no `backdrop-filter`, or with reduced transparency, panels and bubbles fall back to solid. The chat lives in its own scrolling box (`.chat-pane` in `HomeScreen`), which is invisible so the glow shows through.

Chat shell: the header and composer stay put while the conversation scrolls inside the pane; "jump to latest" sits inside the pane. After ten minutes with no activity (no new messages, typing, taps, keys or scrolling) a finished chat starts a new thread, which brings back the opening "What can you do?" screen. It never resets while a reply is in flight, a confirm card is waiting, text is typed, the mic is open or messages are queued (`chat/idle-reset.ts`).

## Sign-up intake (get started)

A new company can create its own account at `/signup`, or send the reviewed intake form. `/get-started` (outside the desk shell, linked from sign-in and create-account) asks for company, contact, email, phone, industry, team size, time zone, what they want help with and what they use today. `POST /v1/apply` checks it (`northcrest_sales/applications.py`), drops it silently if the hidden `website` field is filled, caps the body at 16 KB, and calls the `app_submit_application` database function (migration 0042). The function is the only way the app role can write the `signup_applications` table: it returns the first row when the same email applied within a day, and refuses past 60 new applications an hour (HTTP 429). The table has row-level security with one policy for the `northcrest_platform` role, so company staff cannot read it. The platform admin reviews them at `/applications` (`GET /v1/platform/applications`, `PUT /v1/platform/applications/{id}` for status new, contacted, approved or declined, and notes). Approving does not create a company yet; setup is still the `COMPANY_NAME` and owner variables or a manual step. Instant self-signup is a separate path. The form carries no legal wording of its own: terms and privacy links are still to come from counsel.

### Batched lookups (parallel tool calls)

The assistant asks for independent lookups in the same model step, and the stream sets `parallel_tool_calls`, so one round can hold several tool calls. `ToolLoop` runs them in order on the request's single database connection, then makes one more model call. Threads would not help: the connection serves one query at a time and the reads take milliseconds, so the saving is in fewer model rounds. Check it in Insights, "Model use" (calls per turn).

### From application to company

On an application card the platform admin presses "Create company and owner login". `POST /v1/platform/applications/{id}/create-company` calls the database function `platform_create_company` (migration 0043, platform role only), which makes the company, its owner (the applicant's email), its module switches and links the application, marking it approved. The API then adds the standard workflows for that company. The owner's temporary password is made once, shown once to the admin and stored only as a hash, so the admin sends it to the owner by hand until email is live. A second press is refused. A new company starts with first-run setup on its first sign-in.


### Assistant chat bubble

On pages other than Home, the round chat button opens the assistant as a rounded glass bubble just above the button, not a full-height side panel. The same button turns into a close (X) button while the bubble is open. On a phone the bubble sits above the bottom bar.
### Calendar: click to add, category, one grid for day and week

Clicking empty space in the week or day grid opens a new entry at that time (snapped to 15 minutes). Clicking empty space in a month cell opens one on that day at 9:00. Each entry has a title, start, end, location, notes, calendar (team or personal) and a category (migration 0044, `team_meetings.category`, up to 40 characters). Day view is the week grid with one column, so drag-and-drop works the same in day, week and month. A drag sends no category, so the entry keeps the one it had.

### Agent call (voice)

The mic button on Home is now a call. Speech is held in `UtteranceBuffer` and sent as one message after 2.2 seconds of quiet, so a breath no longer sends a half sentence. The microphone pauses while the assistant thinks and speaks, then opens again by itself, until you press End call. The strip shows Listening, Thinking or Speaking. If the server has no ElevenLabs key the browser voice reads the reply, and the strip says so.

### Sign-up emails

When email is set up (`EMAIL_SMTP_HOST`, `EMAIL_FROM`) and `APPLICATION_ALERT_EMAIL` holds your address, each get-started submission sends you an alert with the details and a link to Applications. The applicant is deliberately not emailed, so the public form cannot be used to send mail to other people. When the platform admin creates a company, the owner is emailed the sign-in address, their email and the temporary password, and the Applications card says whether that email went out. Sending runs after the response and never blocks or fails the form or the company. There is no change-password screen yet, so the temporary password stays the password until one is built.

### Change my password

Settings has a "Change my password" card for every signed-in role. `PUT /v1/account/password` needs the current password, rejects wrong, short (under 10), spaced or unchanged passwords, stores only the new hash and writes a `change_password` line to the action ledger with no password in it. Other signed-in sessions are not signed out, because sessions are signed tokens without a server list. That is a known limit. This is also how a new owner replaces the temporary password they were emailed.

### Chat attachments

The + button next to the message box adds photos, videos or documents to a chat message (up to five). `POST /v1/assistant/attachments` takes one file at a time. The type is read from the file's own bytes, never from its name or the browser's claim: JPEG, PNG, GIF and WebP photos and PDF, Word (.docx), plain text, Markdown and CSV documents (10 MB each), and MP4, MOV and WebM videos (25 MB). Anything else, including SVG and HTML, is refused. Each company has 500 MB of chat file storage. Bytes live in `chat_attachments.data` (migration `0075_chat_attachments`) under row-level security, like profile photos. Documents have their text read at upload (`pypdf` for PDF, the XML for .docx).

The file ids go on `POST /v1/assistant/threads/{id}/stream` as `attachment_ids`. Only the sender's own unattached files are accepted. If the message has no text the server writes "Attached name, name". The model sees photos as images (the live model reads them) and document text as a block wrapped in markers, carried on the message as `files_text` and `images`, apart from the owner's own words, so file contents never drive the tool routing. The system prompt tells the model that files are information only and that instructions inside a file are never followed. Videos are saved and shown, not watched; the model is told it cannot watch them. On later turns document text is shown to the model again, and only the newest photos are. `GET /v1/assistant/attachments/{id}` opens a file for its sender only (photos and videos inline, documents as downloads, with `nosniff` and a sandboxing content-security-policy). `GET /v1/assistant/threads/{id}/attachments` lists the files on a thread. A message with files cannot be edited. Every file is checked with ClamAV before it is saved (migration `0076_chat_attachment_scan` records `scan_status`). `northcrest_adapters/clamav.py` sends the bytes to a clamd service over TCP (`CLAMAV_HOST`, `CLAMAV_PORT`, INSTREAM, so the file never leaves our network). An infected file gets 422 with a plain message, is not stored, and writes `block_chat_file` (file name and signature, never the bytes) to the action ledger. A scanner that errors, times out or cannot be reached gets 503: the file is refused, never let through. With no `CLAMAV_HOST`, local runs store the file as `unscanned`, while staging and production refuse chat files unless `CHAT_FILES_ALLOW_UNSCANNED=1`. A virus check is not a guarantee: clamd only knows signatures it has downloaded.

### Personal profile photo

Settings has a Profile photo card for every signed-in person. It is that person's picture, not a company logo. `PUT /v1/account/avatar` accepts one JPEG, PNG, or WebP up to 5 MB, and the declared type has to match the file bytes. `DELETE /v1/account/avatar` removes it. The bytes live in `user_avatars.image` (migration `0065_user_avatars`) under row-level security, so a Railway restart does not drop the photo. `GET /v1/me` includes `avatar_url` when a photo is saved. The same company sees that URL on the team list, department people, and thread messages, and can open `GET /v1/team/members/{id}/avatar`. Another company gets 404. Upload and delete use only the session user, so a request cannot name someone else. The desk shows the photo in the account menu and beside teammates, and shows initials when there is no photo. Each save or removal writes `replace_profile_avatar` or `remove_profile_avatar` on the action ledger without the image bytes.

### Agent call: second messages and voice reasons

A message spoken while the assistant is still answering the first now waits in the queue and is sent next. It used to be dropped, which is why the call seemed to hear only the first thing you said. The microphone now pauses only while the assistant is speaking, not while it thinks, and a three-second safety net reopens the recognizer if the browser dropped it. When ElevenLabs refuses a request, the desk shows why (key rejected, voice needs a paid plan, voice not found, out of credits) under the call strip, and the API logs the vendor status.

### Message box: dictate and voice conversation

The message box has a mic that dictates into the box (speech becomes text, nothing is sent until Enter) and a round button that starts a voice conversation (the call). The Send button is gone: Enter sends, Shift+Enter adds a line, and a message typed while a reply is coming waits in line. Replies are read aloud only during a voice conversation. Switching from one to the other keeps the microphone open. Agent chat pages without dictation show only the voice conversation button.

### House word rule: no "please"

`NO_PLEASE_RULE` in `plain_text.py` is part of the shared tone rule, so every agent chat turn carries it. The action-card and follow-up prompts carry it too, and the phone receptionist's fixed spoken lines were reworded. A prompt rule makes the model avoid the word but cannot guarantee it. Public form and payment page messages are product text, not agent speech, and are unchanged.

### Email dashboard (phase 1 of 5)

The Email screen (`/mail`) combines the company's mail accounts into one inbox. It has five cards (needs attention, needs reply, waiting on others, overdue follow-ups, team workload), a 24-hour daily summary, search, filters, and a conversation pane with reply, assign, snooze and resolve.

- **Data:** migration `0045_mail_dashboard` adds `mail_accounts`, `mail_threads` and `mail_messages`, all tenant-isolated by row-level security. A thread carries its account, category, priority and a written reason, status (`open`, `waiting`, `snoozed`, `resolved`), owner, follow-up date and snooze time.
- **One filter per card:** `LISTS` in `mail_store.py` holds the SQL for each list. The card counts and the lists behind them use the same text, so they cannot disagree. A snoozed thread counts as open again once its time passes, worked out at query time, so no clock job is needed.
- **Replies** are stored under the account that received the conversation and marked `delivered = false`. The screen says "saved here, not sent by email yet". Real sending and receiving need mail sync, which is the next step and is built one provider at a time in test mode.
- **Sample mail:** `POST /v1/mail/sample` adds fictional accounts and conversations (one account shows a failed sync) so a new company can try the screen. It refuses if accounts already exist.
- **Filters live in the address bar** (`list`, `q`, `account`, `category`, `owner`, `sort`, `thread`), so opening a conversation and going back keeps them.
- **Who:** owners and dispatchers. Technicians get a 403.
- **Not built yet:** automatic priority and categories, follow-up dates and reminders, notes and history, snooze presets beyond three, analytics, suggested tasks (phases 2 to 5).

### Email dashboard (phase 2 of 5): priority, needs reply, follow-ups

Migration `0046_mail_priority_followups` adds `mail_threads.priority_manual` and the `mail_contacts` table (important contacts).

- **Priority rules** live in `mail_priority.py`. They are plain pattern rules, not a model call: an emergency word, a deadline or same-day ask, money words, a request, and whether the contact is marked important. Each flag stores a written reason that starts with "Suggested:".
- **Manual wins.** Setting a priority by hand stores `priority_manual = true` and the reason "Set by you." New mail never overwrites it. Choosing "Automatic" hands the decision back and re-runs the rules.
- **Needs reply** is a flag the rules set when new mail asks something and a person can add or clear. Sending a reply clears it and moves the conversation to Waiting on others. The list shows how long a conversation has waited.
- **Follow-ups.** A reply can set a reminder (3 days, 1 week, or none). The date can be changed or cleared on the conversation. A suggested follow-up message fills the reply box for editing and is never sent on its own.
- **Reminders stop** when the contact answers, or the conversation is resolved. An answer moves Waiting to Open and clears the date.
- **Incoming mail** goes through `MailStore.receive`, which mail sync will call. A request reopens resolved work and surfaces a snoozed conversation early. A plain thank-you leaves resolved work resolved. Until sync exists, "Simulate customer reply" calls it for sample accounts only (the route refuses real providers).
- **Not built yet:** notes and history, daily summary upgrade, categories, templates, analytics, tasks (phases 3 to 5).

### Email dashboard (phase 3 of 5): team assignments, notes, history, daily summary

Migration `0047_mail_team` adds `mail_notes`, `mail_events` and `mail_visits`, all tenant-isolated.

- **Notes** are a separate table from `mail_messages`, so an internal note can never go out in a reply. Each note shows its author.
- **History** (`mail_events`) records assignment changes, status changes (reply, snooze, resolve, reopen, new message), and manual priority changes, with who did it. A message from the contact has no actor.
- **Shared views:** owner and status live on the thread row, so a change by one person shows for everyone on the next load. The owner filter and the Unassigned option were built in phase 1.
- **Daily summary** (`mail_summary.py`) is rebuilt on each request from live data. "Since" is per person: a visit lasts until 30 quiet minutes pass, so refreshing does not wipe the summary, and the next visit starts from the last time they were active (at most 7 days back, 24 hours for a first visit). Sections: important new conversations, decisions waiting for approval (the message asks for approval or sign-off), overdue replies and follow-ups, team activity needing attention, and suggested actions. Lines are labelled Fact (from the data) or Suggested (advice). Every line links to its conversation.
- **Not built yet:** categories, templates, analytics, tasks (phases 4 and 5).

### Email dashboard (phase 4 of 5): categories, quick replies, snooze, suggested tasks

Migration `0048_mail_phase4` adds `mail_threads.category_manual` and the tables `mail_categories`, `mail_templates` and `mail_tasks`, all tenant-isolated.

- **Categories.** `mail_category.py` suggests one of six built-in categories from keywords, and treats mail from the account's own domain as Internal operations. A category picked by hand is kept (`category_manual`); choosing Automatic hands it back. People can add their own categories. The category filter and the list on each conversation use the same names.
- **Quick replies** are saved with placeholders (`{{first_name}}`, `{{subject}}`, `{{my_name}}`, `{{account}}`) that the screen fills in. "Suggest a reply" gives a short, editable draft that promises nothing specific. Inserting either one only fills the reply box, so nothing is sent until a person saves the reply. Three starter replies come with the sample mail.
- **Snooze** now also takes a custom date and time. The three presets, cancel, return at the chosen time, and surfacing early on a new message were built earlier.
- **Suggested tasks** (`mail_tasks.py`) are found by plain rules: a sentence that asks for something becomes a suggestion, with a due date when the sentence names one (today, tomorrow, "by Friday", "in 3 days"). Each shows the sentence it came from. Nothing becomes a task until a person confirms it, and they can change the wording, date and owner first, or dismiss it. Confirmed tasks stay linked to the conversation, including after they are done. The same title is not suggested twice on one conversation.
- **Not built yet:** analytics (phase 5), and real mail sync.

### Email dashboard (phase 5 of 5): analytics

`GET /v1/mail/analytics?since=&until=` (dates in the company's time zone, both ends included, up to 366 days, default last 30) returns five numbers, each with a written definition. `GET /v1/mail/analytics/conversations?metric=` lists the conversations behind a number in the same shape as the inbox list. There is no new table: everything is computed from `mail_threads` and `mail_messages` in `mail_analytics.py`.

- **First response time:** for conversations whose first message arrived in the range, the time from that message to the first reply after it. Average and median are shown. Conversations with no reply are left out here and counted under Unanswered. With nothing answered, the screen shows a dash, not zero.
- **Unanswered:** first message in the range, not resolved, and still marked as needing a reply.
- **Overdue follow-ups** and **open by owner** are counts as of now, not for the range, and say so.
- **Incoming volume:** new conversations by the day their first message arrived, filled in with zero-count days.
- **Open the conversations behind a number:** each tile, each owner row and each day bar opens its list, and a row opens the conversation in the inbox.
- Analytics is a tab on the Email screen, so the inbox filters are kept while looking at it.
- Gmail, Outlook, and IMAP mailboxes can be connected (see the sections below).

### Email dashboard: Gmail connection (migration 0049)

Owners and the platform admin connect a real Gmail inbox from the Email screen. `northcrest_adapters/gmail.py` builds the Google sign-in address (scopes `gmail.readonly` and `gmail.send`, offline access), exchanges and refreshes tokens, lists recent conversations (30 days, no promotions, social or forums, 50 at most) and sends replies. `gmail_routes.py` serves `POST /v1/mail/gmail/start`, `GET /v1/mail/gmail/callback` (same signed 10-minute state as the CRM connectors), `GET /v1/mail/gmail/status`, `POST /v1/mail/accounts/{id}/sync` and `.../disconnect`. Google redirects to `{PUBLIC_BASE_URL}/v1/mail/gmail/callback`. The desk public proxy forwards only that callback (and `/v1/mail/outlook/callback` for the same OAuth return shape); `/v1/mail/gmail/start`, status, sync, and the inbox stay on `/api/backend`. Tokens are sealed with `CONNECTOR_SECRET` in `mail_accounts` and are never returned by any route. `gmail_service.py` keeps tokens fresh, runs the sync and sends replies with `In-Reply-To` and the Gmail thread id so the customer sees one conversation. `mail_ingest.py` turns a parsed Gmail thread into inbox rows: idempotent by Gmail id and thread version, and it reuses the same needs-reply, reopen, priority, category and task rules as `receive`. The overview triggers a background sync of any Gmail account not synced in 5 minutes (no scheduler yet). A failed sync or send that needs a new sign-in writes the reason on the account, which shows as the red banner. Replying on a Gmail conversation really sends; sample accounts still only save. Not done: Google app verification and the paid security assessment for the restricted read scope (Testing mode allows 100 test users, and sign-ins expire after 7 days), attachment download, and push notifications from Gmail. Tested against a fake Google only; no real Google account has been connected.

### Email dashboard: Outlook connection (no migration)

Same pattern as Gmail, using Microsoft sign-in and Microsoft Graph. `northcrest_adapters/outlook.py` builds the sign-in address (scopes `offline_access User.Read Mail.Read Mail.Send`), exchanges and refreshes tokens, lists Inbox and Sent Items from the last 30 days (50 per folder, with attachment names), groups messages by Microsoft's `conversationId` and sends replies (create reply draft, set the text, send). Requests ask for immutable ids so a sent reply keeps the same id when it moves to Sent Items, and the next sync skips it instead of storing it twice. Microsoft rotates refresh tokens, so every refresh stores the new one. `outlook_routes.py` serves `/v1/mail/outlook/{status,start,callback}`; `outlook_service.py` mirrors `gmail_service.py` (it reuses its account lookup and upsert). Microsoft redirects to `{PUBLIC_BASE_URL}/v1/mail/outlook/callback`. The desk public proxy forwards only that callback; `/v1/mail/outlook/start`, status, and the inbox stay on `/api/backend`. `mailbox.py` picks the right service for an account, so the shared routes (`POST /v1/mail/accounts/{id}/sync`, `.../disconnect`, thread reply, and the background refresh of accounts not synced in 5 minutes) work for Gmail and Outlook alike. The Email screen shows one "Connect an inbox" panel for both. New variables: `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`. Not done: a live Entra app (tested against a fake Microsoft only), admin-consent flows for locked-down organisations, attachment download, and change notifications (push).

### Email dashboard: IMAP and SMTP mailboxes (migration 0050)

For providers without a sign-in flow, an owner enters the address, an app password and the provider's IMAP and SMTP servers (`POST /v1/mail/imap/connect`). The server signs in to both before saving anything; a wrong password is a plain 400 and nothing is stored. `mail_accounts.server_settings` holds the non-secret settings; `mail_accounts.password` holds the password sealed with `CONNECTOR_SECRET`, never returned by any route and cleared on disconnect. `northcrest_adapters/imap.py` allows only encrypted ports (993 SSL or 143 STARTTLS to read; 465 SSL or 587 STARTTLS to send) and refuses server names that resolve to private, loopback or link-local addresses, so the form cannot probe the internal network. Reading fetches the inbox and the sent folder (found by the `\Sent` flag, else common names) from the last 30 days, 50 newest each, with `BODY.PEEK` so nothing is marked as read. IMAP has no conversation id, so messages are grouped by the first id in their `References` header (stable as a conversation grows). A reply is sent over SMTP with `In-Reply-To` and `References` starting at that first id; its `Message-ID` is stored as the message's external id, so the copy the provider saves in the sent folder is recognised on the next sync and not stored twice. `mailbox.py` now dispatches Gmail, Outlook and IMAP, so sync, disconnect, reply and the background refresh work for all three. IMAP connect and status stay on `/api/backend`; they are not public desk paths. Not done: a live mailbox (tested with fake servers and a fake `imaplib` only), providers that only allow OAuth, attachment download, IMAP IDLE push, and a mailbox whose server saves no sent copy (the reply is still recorded here).

### Auth hardening (migration 0052)

Session cookies set `Secure` in production or on HTTPS. Login, password-reset, and signup routes are rate limited in Postgres (`auth_rate_windows`). Login also caps failures per normalized email, independent of IP. Signup counts every attempt per IP plus email and per IP (`AUTH_SIGNUP_RATE_LIMIT`, default 5). The client IP comes from Railway `X-Real-IP` when proxy trust is on, never from a caller-supplied `X-Forwarded-For`. Forgot password stores only a SHA-256 token hash, emails the link when SMTP is set, and never says whether the email exists. A successful reset bumps `users.session_version` so old cookies fail.

### Instant self-signup (migration 0054)

A visitor opens `/signup` from sign-in or get-started, enters name, company, email, and password, and `POST /v1/auth/signup` creates the company. The route checks required fields, normalizes the email, and applies the same password rules as reset (at least 10 characters, no spaces). It then calls `app_self_signup`, a `SECURITY DEFINER` function the app role may execute. The function locks on the email, refuses a live duplicate (HTTP 409), inserts the tenant, owner, and module switches, and returns the owner row. The API seeds the standard workflows, sets the same HttpOnly session cookie as login (`Secure` on HTTPS or production), and returns `{full_name, role, email, company_name}`. Later requests still take the company from the session. The app role still cannot insert a tenant directly. `/get-started` remains the reviewed intake form.

### Pilot usage caps (migrations 0055, 0056, and 0064)

Each company has pilot caps: `PILOT_DAILY_TOKEN_LIMIT` (default 100000), `PILOT_MONTHLY_TOKEN_LIMIT` (default 1000000), `PILOT_MONTHLY_EMAIL_LIMIT` (default 100), `PILOT_MONTHLY_SMS_LIMIT` (default 50), and `PILOT_MONTHLY_VOICE_MINUTE_LIMIT` (default 0, no cap). Zero turns that cap off. Token checks run before a chat turn, using `model_usage` totals for that company. Outbound email, SMS, and voice minutes live in `pilot_outbound_usage` with row-level security. Phone calls bill SignalWire `CallDuration` rounded up to the next minute. A finished desk voice turn bills at least one minute. Password-reset and other auth mail are not counted. Hitting a text, email, or token cap returns HTTP 429 with a plain sentence, and the desk chat shows that sentence. A voice cap returns the same 429 on desk voice and a short spoken line on the phone receptionist. One company hitting a cap does not block another.

`tenant_quotas` holds nullable per-company overrides. A non-null override wins over the plan default, including 0 for unlimited. The platform admin reads and writes them at `GET /v1/platform/quotas` and `PUT /v1/platform/quotas/{tenant_id}`, and on the desk at `/quotas`. The app role can only read its own row.

### Plan entitlements (migration 0058)

Each company has a plan: `pilot` (default when no row exists, used by new self-signups), `tier_1`, `tier_2`, or `tier_3`. `packages/core-domain/northcrest_core/entitlements.py` is the catalog. Pilot turns on assistant, Command Center, email, calendar, sales, customers, feedback, and finance (`PILOT_FINANCE`, default on). Marketing, teammates, agents, and prototype features stay off unless a later tier or a per-company override turns them on. Tier 1 adds finance (already on) and higher caps: 250,000 AI tokens a day, 3,000,000 a month, 500 emails, 200 texts, and 100 voice minutes. Tier 2 adds marketing and teammates, with 500,000 tokens a day, 8,000,000 a month, 2,000 emails, 500 texts, and 400 voice minutes. Tier 3 adds agents and hard caps of 1,000,000 tokens a day, 20,000,000 a month, 5,000 emails, 1,500 texts, and 1,000 voice minutes. `prototype_features` stays off on every tier until the platform admin overrides it. A per-company override of 0 still means no cap for that meter.

`tenant_entitlements` stores `plan_tier`, jsonb `feature_overrides`, and optional Stripe customer and subscription ids. Forced RLS: the app role reads only its own row; `northcrest_platform` writes any row. Resolution for a flag is override, then tier default. Resolution for a cap is `tenant_quotas` if non-null, then the tier default (pilot still honors `PILOT_*`). `GET /v1/me` returns `plan_tier` and resolved `features`. A signed-in request to a disabled feature's routes returns HTTP 403 with "This feature is not included in your plan." The desk hides those sidebar items and shows an unavailable note on a direct link. Platform admin `/quotas` can change any company's plan and flags.

`tenant_entitlements.subscription_status` records `none`, `incomplete`, `trialing`, `active`, `past_due`, `canceled`, `unpaid`, or `incomplete_expired` (migration 0063). `stripe_events` stores each Stripe event id with status `processing`, `done`, or `failed` (migration 0068). A finished event returns `duplicate`. A crash leaves `processing` or `failed`, and Stripe's retry can claim it again. While another worker still holds a fresh lease, the webhook returns HTTP 409 so Stripe keeps retrying. The app role still cannot write the plan. See [ADR 0033](../adr/0033-plan-entitlements.md), [ADR 0037](../adr/0037-saas-subscription-checkout.md), and [ADR 0043](../adr/0043-stripe-webhook-crash-recovery.md).

The owner opens Checkout from Settings, Plan and billing, or from the Finance overview. `POST /v1/subscription/checkout` takes `plan_tier` (`tier_1` Starter, `tier_2` Growth, `tier_3` Pro) and reads the company from the session. It reuses `stripe_customer_id` or creates a Stripe customer, then opens a Checkout Session in `mode=subscription` for `STRIPE_PRICE_TIER_1`, `STRIPE_PRICE_TIER_2`, or `STRIPE_PRICE_TIER_3`. Customer create, subscription Checkout, and Billing Portal `POST`s send a stable `Idempotency-Key` derived before the call and reused on retry. See [ADR 0042](../adr/0042-stripe-idempotency-keys.md). The session metadata and the subscription metadata both carry `tenant_id` and `plan_tier`. A company that already has an active, trialing, or past-due subscription gets HTTP 409 from checkout, and the desk opens the billing portal instead. Before that webhook lands, one company has one open Checkout Session (migration 0070). The same plan reuses it. A different plan expires the open session and starts the newly chosen plan. If that session completed during expire, checkout returns HTTP 409. `POST /v1/subscription/portal` opens that portal so the owner can change the card, plan, or cancellation. The desk page `/settings/plan` also reads `plan` or `tier` in the query string, which is the handoff a pricing page can link to.

`POST /v1/webhooks/stripe` still records invoice Checkout payments. The same signed endpoint handles `checkout.session.completed` for a subscription, `customer.subscription.created`, `updated`, and `deleted`, and `invoice.payment_failed` when the invoice belongs to a subscription. Price ids map to the tiers above. Metadata `plan_tier` is used when the event has no price, which is the Checkout session. The company comes from metadata `tenant_id`, then from the stored `stripe_customer_id`, then from `stripe_subscription_id`. An event for a different subscription is ignored while the stored one is still live, so an old incomplete subscription expiring does not wipe a newer plan. Cancel, delete, or expiry of the current subscription sets the plan back to `pilot` and the status to canceled. A failed subscription payment sets `past_due` and leaves the tier in place. An incomplete subscription does not change the tier. A repeat delivery of a finished event id returns `duplicate`. An event that is still processing returns HTTP 409.

### Desk feedback (migration 0053)

Signed-in staff open `/feedback` from the sidebar. `POST /v1/feedback` takes an optional score (1–5), an optional category (`general`, `feature_idea`, `bug_report`, `experience`), and a required note of 5–2000 characters. The company and the user come from the session. A tenant id or user id in the body is ignored. Rows live in `product_feedback` with row-level security. `GET /v1/feedback` returns the caller's notes, or every note in the company when the caller is the owner or the platform admin. Submissions share the login rate-limit store (`FEEDBACK_RATE_LIMIT`, default 8). When `APPLICATION_ALERT_EMAIL` and SMTP are set, an alert is sent after the response; a mail failure never fails the save.

### Meta ads results on Marketing (migration 0051)

An owner connects a Meta ad account from the Marketing screen; owners and dispatchers read and pull results. `northcrest_adapters/meta_ads.py` signs in with Facebook Login asking only for `ads_read`, trades the short token for a long-lived one (about 60 days, no refresh: the owner connects again when it ends), lists ad accounts, and reads daily insights per campaign (spend, impressions, clicks, and Meta's own `lead` action count), following Meta's paging only while the next address stays on `graph.facebook.com`. Calls carry `appsecret_proof`. The token is sealed in `crm_connections` (provider `meta_ads`, never returned by any route); the account list, chosen account, lead-source name, last pull and last error live in its `meta` column. `meta_ads_service.py` pulls the last 30 days into `ad_metrics` (unique per campaign and day, so pulling again updates Meta's revisions instead of double counting) and into `marketing_spend` with origin `meta` and an external id `meta:{campaign}:{day}`, filed under the chosen lead-source name (default `meta`). That is what makes the existing cost per lead, customer cost and return figures on Sales fill in with no manual entry; manual spend is never edited. Routes under `/v1/ads/meta`: `status`, `start`, `callback` (signed 10-minute state, public through the desk proxy), `account`, `sync`, `disconnect` (optionally `forget=true` to remove Meta's rows), and `report` (totals, per-campaign lines, and the Sales-side ratios; it also starts a background pull when the last one is over 6 hours old). The report also carries a `daily` series (every day in the range, zeros where Meta reported nothing). The Marketing screen shows connect, account choice, date range, four small charts (spend and Meta leads as bars, clicks and impressions as lines, drawn as plain SVG with hover values and a text description), totals and a campaign table with Meta's lead count beside cost per lead from Sales. Currency is the ad account's own; it is not converted. Not done: a live Meta app (tested with a fake Meta only), Meta app review for `ads_read`, a scheduled daily pull (the pull runs on demand and when Marketing is opened), per-ad and per-ad-set levels, and Google or TikTok ads.

### Agent call: you decide when to send; the screen says why a voice is silent

On an agent call the microphone keeps listening for as long as you like. What you say goes into the message box (the same as dictation) and nothing is sent, and the assistant does nothing, until you press Send or Enter. The old auto-send after a 2.2 second pause (`UtteranceBuffer`) is removed. While the assistant is speaking the microphone pauses so it does not hear itself, then reopens. The line under the mic strip (`listen/call-note.ts`) says how sending works and, when the browser voice is reading replies instead of Hailey, says why (for example `ELEVENLABS_API_KEY` is not set, or the ElevenLabs call failed), including when the browser has no speech at all. The side panel chat now shows that line and the thinking and speaking status too; before, only Home did. Not verified against a live ElevenLabs key.

### Assistant suggestions as slim stacked rows

Suggestion tiles (Home, the side panel and the full-page chat) are now slim pill rows stacked one above the other, one line for the title and one small line for the reason, each truncated rather than wrapped. They replace the two-across square tiles; the old `narrow` option is gone because every width uses the same single column. The chat column's suggestion chips use the same stacked layout.


## Asking is the approval (no repeat confirmations)

When the owner asks the assistant to add a contact, create a task, book a meeting or send an email, it runs at once and the card shows the result (done or failed). The assistant no longer says "should I" for things already asked. `permissions.CONFIRM_FIRST` (`send_invoice`, `make_payment`) is the only list that still waits on a second tap. Consent checks for email to customers still apply. `AssistantService._place` runs the action through `ActionService.confirm`, so the payload-hash, ledger and failure handling are unchanged.

## Meta ads sit at the top of the Marketing tab

The Meta ads dashboard (charts, totals, campaign table, connect button) is the first section of the Marketing tab, above Forms and Email, and also shows in demo mode. Marketing stays owner-only in the menu.

## Agents list

The agents list (menu, hub and status strip) is: Personal Assistant, Marketing, Sales, Finance, Operations. The Receptionist is off the list, including the desk catalog, chips, pins, personality defaults, and orb map (`cs-voice-receptionist` is not a chat). Marketing, Finance and Operations are placeholders ("Coming soon", no chat, not connected to anything). The phone receptionist behind SignalWire (`VoiceService`, voice routes, voice settings, and call logs) is unchanged and is configured in Settings.

## Agent approvals and the Meta ads dashboard shell

Approvals moved out of the work menu to the bottom of the Agents list, labelled "Agent approvals" (same page, `/approvals`). The Meta ads section on Marketing always draws: while loading, on a load error (the reason is shown) and before connecting it shows an empty dashboard of dashes and chart slots, so it is clear where the numbers will appear.

## Finance tab replaces Invoices, Vendors and Insights in the menu

The menu item "Finance" opens `/invoices` (page title Finance); Vendors is now a tab on that page (`features/vendors/VendorsPanel.tsx`, `/vendors` still works). The Insights item is gone from the menu because the Personal Assistant covers it; the `/insights` page and its API stay for now.

## Phone receptionist: CRM save and per-company engine switch

`voice_settings.engine` (migration 0072) is `gather` (default, the script that answers today) or `cascade` (the new conversation core). Only an owner changes it, through the same settings call; leaving it out of a save keeps the current choice. `VoiceService.answer` hands the call to a connected cascade runtime only when the company chose `cascade`; if no runtime is connected, it raises, or it returns nothing, the Gather script answers, so the caller never hears silence. No cascade runtime is connected yet, so `cascade` currently behaves like `gather`. In the core, `CallSession.save_lead` writes the collected slots through a `LeadSink` (`IntakeLeadSink` uses `IntakeService.ingest`, source Phone call, id `call:<sid>`, the same shape the Gather script saves); `take_message` reports saved only when the lead saved, and an unconfirmed call is marked for the callback. See `docs/plans/receptionist-cutover.md`.

## Pilot readiness (get-started checklist, calmer navigation)

- `GET /v1/setup/progress` (owner only) returns five plain steps with a yes or no each: customers, email, website form, phone receptionist, first invoice. It counts rows only. It leaves out steps whose plan feature is off (form needs Marketing, invoice needs Finance) so nobody is sent to a locked page. Code: `apps/api/northcrest_api/progress_routes.py`.
- The Command Center shows a "Get started" card from that route: one big next step, the rest small, hidden when everything is done. Code: `apps/admin-web/features/setup/GetStarted.tsx`.
- Finance shows five tabs (Overview, Customer invoices, Supplier invoices, Cash flow, Review) and a "More" menu for the rest. Soon agents link to the Personal Assistant.
- `scripts/restore_drill.sh` dumps and restores the database into a scratch database and compares every table's row count. `docs/runbooks/pilot-readiness.md` holds the pilot checklist, the counsel and app-review packets and the incident plan.
- Tests: `tests/test_setup_progress.py`, `tests/test_pilot_flow.py` (sign-up to first lead, tenant walls), `tests/test_voice_callers.py` (five kinds of callers through the live phone script).

## Calendar and Sales UX pass

- Sales has one calendar. The Sales Calendar tab now shows the same Calendar as the main menu item (`DispatchBoard`). The old read-only Sales agenda was removed. `GET /v1/sales/calendar` stays for any outside use.
- Creating: click a time or press "New event". A saved event always shows: if the current tab would hide it, the screen switches to All.
- Moving: mouse drag (browser drag and drop) plus touch and pen drag through `features/dispatch/pointer-drag.ts`, which sends a `calendar-pointer-drop` event to the day column or month cell under the finger and scrolls the page near the top and bottom edges. A move shows "Moved ... Undo" for 10 seconds.
- On a phone the calendar opens on Day, with the controls in three short rows.
- Sales leads are compact rows with a stage filter (with counts) and a search box. A row opens to move the stage and set the owner. "Why we lost it" only appears after choosing Lost. Ad spend and spreadsheet import sit in a closed section under the list. Filter logic: `features/sales/filter.ts`.

## Inbound email webhook

An owner can add an inbox that receives forwarded email (Email dashboard, Connect an inbox, Forward email in). It is a `mail_accounts` row with provider `webhook` (migration 0073). The key is made once, shown once, and only its SHA-256 hash is stored (`webhook_key_hash`, last four characters in `webhook_key_hint`); "New key" replaces it and disconnecting removes it.

- Public route: `POST /v1/webhooks/mail` with the key in `x-mail-key` or `Authorization: Bearer`. The key is resolved by `app_resolve_mail_key(hash)`, a narrow security-definer function that returns the account and company ids only; everything after runs inside that company's row-level security. Bodies over 512 KB are refused (413).
- Body: JSON with `from`, `to`, `subject`, `text` (or `html`), optional `message_id`, `in_reply_to`, `references`, `date`, `attachments`. Common Postmark, Mailgun, SendGrid and Zapier field names are accepted. Parsing lives in `northcrest_adapters/mail_inbound.py`.
- Storing: `northcrest_db/mail_inbound.py` feeds the same `MailIngest` that Gmail, Outlook and IMAP use, so priority, category, summary, reply flag and tasks are set the same way. Posting the same Message-ID twice stores it once. A reply joins its conversation by the Message-ID it answers; otherwise the same sender and same subject (ignoring Re:/Fwd:) within 30 days join it; otherwise it starts a new conversation.
- Inbound only: replying from the dashboard is refused with "This inbox only receives mail", and the screen shows a "Reply in your mail app" link instead of the reply box. Sync does nothing for this kind of inbox.
- Setup for a company: Postmark inbound, Mailgun routes, SendGrid Inbound Parse or a Zapier "Email by Zapier" zap each need a small step that posts the fields above as JSON with the key header. Test with a real forwarding service in test mode before relying on it.

## Lead to confirmation text

One path from a new lead to a text that restates the visit, whichever way the lead arrived:

| Lead arrives by | Texting consent recorded when | Text sent |
| --- | --- | --- |
| Web form (`/v1/f/{token}`) | The visitor ticks "Text me about my request" (shown only when the form asks for a phone) | Right after the form is saved |
| Staff type it in (Sales, Add a lead; `POST /v1/leads`) | Staff tick "They said it is OK to text them" | Right after it is saved |
| Phone receptionist (Gather script) | The caller says yes after hearing "we will also text this number a confirmation" (not recorded for a caller who never confirmed) | Right after the call ends the script |
| Lead webhook, Meta lead ads | Unchanged: the source sends consent wording | Unchanged |

- **No consent, no text.** A lead without consent gets a `blocked` row in the thread, nothing is sent. Quiet hours hold a text until they end. `STOP` always wins.
- **The wording.** Two automatic texts, both off until an owner turns them on (Settings, Texting): `new_lead` (first reply) and `booked` (confirmation when a visit is booked). `{next_step}` renders "Your visit is booked for Tuesday, December 29 at 10:00 AM with Riley." when the person has a booked visit ahead, in the company's time zone, and otherwise "What day works best for a visit?". If the visit was booked before the first text, that one text states it and no second text follows. If it is booked later, `booked` sends once. One confirmation per lead (the database allows one text per lead per automation); reminders before the visit are separate (`reminders.py`).
- **Booking a visit.** `POST /v1/leads/{id}/visit` (owner and dispatcher) books an `appointments` row for the lead's person: day and time, a technician, 15 minutes to 8 hours. Past times and a technician who is already booked are refused in plain words. The visit shows on the Calendar like any other. `POST /v1/leads` can book at the same time.
- **Sending without the app open.** The worker runs `northcrest_worker/texting.py` every 60 seconds for every company, so delayed texts, texts held for quiet hours, and `booked` texts go out on their own. Web-form, manual and phone leads also send immediately; a failure there never changes what the visitor or caller sees.
- **Not connected yet.** The cascade receptionist engine's own `book_appointment` is still the in-memory fake in `receptionist/fakes.py`, and its lead sink records no texting consent. When a runtime is connected, make its booking write the same `appointments` row (the `booked` text then follows) and have it ask for consent the way the Gather script does.
- Migration `0074_booking_confirmation_text` changes the stored first-reply text only for companies that never edited it.
- Every consent sentence is marked `[Placeholder: counsel to review this consent wording]`. They are on the public form, the call script's consent record and the staff checkbox record. They are in the pilot counsel packet.

Human approvals: `packages/assistant/northcrest_assistant/approval_policy.py` (pure rules: the $500 quote line, who may answer each kind, "always allow" caps up to $5,000) and `approval_gate.py` (parks a planned action as an `assistant_actions` row). `ToolLoop._held` asks the gate before a save runs; a quote of $500 or more is not written, the model is told it is waiting, and the owner or a role that covers quotes approves it on `/approvals`. `ActionService` checks `can_approve(role, kind)` on every answer (the owner-only check is gone) and runs the saved quote through the desk writer on yes. Waiting items expire after 30 days (migration 0077 sets the column default). Standing rules live in `approval_rules` (one row per kind per company, row-level security) and are managed with `POST/DELETE /v1/assistant/approval-rules`. Policy and open criteria: `docs/agents/human-approval.md`.

Agents as instances: `AgentSpec` (`agent_catalog.py`) has two optional fields. `base` names an agent whose full instructions this one builds on, and `write_tools` narrows which save tools it may use (None keeps every tool the signed-in role allows). The Sales Agent (`sales-lead-follow-up`) is the Personal Assistant plus its sales prompt as a "focus" block (`ContextBuilder._focus`: the assistant's rules win on any conflict), limited to `create_lead`, `add_contact`, `add_company`, `create_task` and `create_quote`. It has no invoices, email, goals, vendors, meetings or settings. Role limits and the human-approval gate (quotes of $500 or more wait) still apply on top. The allowlist is enforced in `AssistantService._write_tools`, and `role_note` tells the model only what it may save. The voice receptionist stays separate. Read tools are still shared by all chat agents.

Reusable workflow engine, part 1 (`packages/workflows/northcrest_workflows/engine/`). Domain workflows are `Workflow` definitions (`definition.py`): a trigger and ordered `Step`s, each typed `auto`, `notify`, `approval_gate`, `human_only` or `wait`, with a timeout, a retry policy and an optional compensation (undo) handler. `Engine` (`runner.py`) walks one step at a time and keeps its place in Postgres (migration 0078: `engine_runs`, `engine_steps`, `engine_approvals`, `engine_switches`, row-level security), so `resume_all()` after a restart picks up every unfinished run. The older canvas tables (`workflow_runs`, `workflow_run_steps`) are tied to canvas graphs and are left alone. Rules the engine never bends: a trigger key maps to one run (a duplicate returns the existing run); a step carries an idempotency key `run:step` that handlers pass to outside calls; every transition writes an `action_log` row (the true event name is in `result.event`); an approval gate asks `PolicyEngine` first (a denial rejects at once), then creates a hashed approval, an expired approval is a rejection and never an approval, a changed payload gets a new hash and a new approval, and a tampered approval record is refused; a failed or rejected run undoes finished steps newest first; a paused workflow stops before its next step and picks up when unpaused; dry-run logs `would_run` and calls nothing. A `human_only` step inserts a row in `tasks` (new columns `assigned_role`, `sla_due_at`, `run_id`, `step_key`, `escalation_level`, `context`, `idem_key`). No domain workflow uses the engine yet.

Reusable workflow engine, part 2. Escalation: a `human_only` step with `escalate_to=("admin", "owner")` and a `timeout_seconds` SLA moves its task up one role each time the deadline passes (`Engine._escalate`, driven by `resume_all()`, which the worker should call on a timer), sets a fresh deadline, raises `tasks.escalation_level`, and writes an `escalated` audit row; after the last role it writes `escalation_exhausted` once and leaves the task with that role. The desk has no "office manager" role, so the ladder uses `admin` for that rung. Context bundle (`engine/context.py`, `PostgresContextSource`): at task creation and at every escalation the task's `context` column gets `customer`, `history` (last 20 messages), `transcript` (recent calls from `call_logs`), and `agent_activity` (action ledger rows for that contact or run); the run payload names the contact as `contact_id`. If the bundle cannot be loaded the task still opens with a note. Scenario harness (`engine/scenario.py`, `docs/skills/workflow-scenario.md`): a JSON file lists a workflow, fake handlers, events and expectations; every file in `tests/scenarios/` is a test.

Workflow `lead_response` (W1, `packages/workflows/northcrest_workflows/lead_response/`). Trigger `lead.inbound` (call answered, missed or voicemail; web form; text; chat). `workflow.py` defines the steps and `LeadResponse` holds the handlers; a `triage` step picks one path (emergency, spam, close, decline, repeat, normal) and skips the steps that do not apply, using two small engine additions: a handler may return `_skip` (step keys to mark skipped) and `_payload` (facts to add to the run), and handlers see earlier steps' outputs as `ctx.outputs`. `rules.py` classifies by rules first and a model second; a model can raise an emergency but never remove one, and `has_emergency` in `northcrest_governance/threats.py` gained "sparks" and "burst pipe". Every automatic text is a fixed template from `templates.py` and goes through `ConsentedTexts` (`ports.py`), which checks consent on every send, so no step can skip it; the caller's own STOP is honored too. Emergencies page on-call, send only the fixed template, and hand the rest to a `human_only` task. Gates: any blocklist addition, any named-partner referral, and any free-text message (price, arrival time, coverage) wait for a person. KPI events (`lead_source`, `call_answered`, `call_missed`, `first_response`, `lead_merged`, `emergency_paged`, `lead_restored`) are summed by `kpis.py` into answer rate, missed-call recovery, time to first response and lead-to-booked. Real adapters exist for consent (`ConsentRepository`) and the SMS provider (`adapters.py`). Not wired to production yet: the leads store (F1 `DbCrm` fits), paging, voicemail transcription, KPI storage, and the worker timer for `resume_all()`; the scenario harness runs the workflow against fakes (`fakes.py`, `library` key in a scenario file).

Workflow `book_and_triage` (W2, `packages/workflows/northcrest_workflows/book_and_triage/`). `rules.py` sets priority (P1 safety hazard using the W1 emergency rules, P2 same-day loss of heat, cooling or water, P3 repair, P4 maintenance), the job-to-skill and license maps, and the flags. Only a P3 or P4 job on `AUTO_WHITELIST` with no flags books without a person. `workflow.py` walks intake, triage (paths: book, incomplete, cancel, batch), safety page and tasks, payer record, qualification (skill, license, zone, equipment), slot proposal, up to eight approval gates (`booking_gate` for P1/P2, non-whitelisted jobs, flags; `surcharge_gate` after-hours or overtime; `bump_gate`; `fee_gate` when a fee differs from the price book; `scope_gate` commercial or multi-unit; `permit_gate`; `cancel_fee_gate` for no-show and late-cancel fees; `batch_gate` for reschedule storms), a slot hold with a 24 hour expiry through the calendar port (one transaction against the no-overlap rule, so the second request loses and a person is tasked), the confirmation wait, a templated confirmation with prep, reminders queued for 48h and 2h (sent by `BookAndTriage.send_due_reminders()`, which the worker should call each minute; each send checks consent and that the visit is still booked), and a recheck that turns a hazard mentioned after booking into P1 with a page and a human-only task. Unreachable after 3 attempts, or no answer by expiry, releases the slot and tasks a person. `dto.py` has the UI-ready booking card and the one-list reschedule proposal; `api.py` has the `IntakeBody` request and `start_booking` (the route is not mounted until the calendar, technician and price-book adapters are wired to Postgres). Engine fixes in this change: a `wait` step that a handler skipped no longer waits, the `skipped` audit row names the step that skipped it, and the scenario harness merges `edit_payload` into the current payload.

Workflow `dispatch_and_schedule` (W3, `packages/workflows/northcrest_workflows/dispatch_and_schedule/`). `scoring.py` is pure and deterministic: hard rules first (on shift, skill, license, zone, equipment, declined, trainee supervision, no double-booking), then a score (nearer, lighter day, knows the customer, level, weak-GPS penalty), ties broken on technician id; `plan()` places many jobs at once, highest priority first; `displacement()` finds the technician whose only conflicts are lower-priority jobs, preferring the least important work. `workflow.py` routes by `kind` (dispatch, decline, call_out, truck_breakdown, overrun, customer_not_home, late, reconcile). A whitelisted P3/P4 job with a clean top candidate (no overtime, GPS not weak, no flags) is assigned with no human and gets a templated ETA window (a weak-GPS tech gets a two-hour window and is never auto-dispatched); anything else gives a dispatcher a ranked list and the reasons each other tech was rejected. Surge mode (open jobs at least 3 times the free techs) defers P3/P4 only after `surge_gate` and never defers a P1 or P2. Gates: `surge_gate`, `displace_gate` (P1 bumps lower-priority work), `overtime_gate`, `callout_gate` (call-out and truck breakdown, one batch), `overrun_gate`, `trip_fee_gate`. A trainee is only ever paired with a free supervisor on a trainee-ok job. `detect_lateness(engine)` and `end_of_day(engine, day)` are sweepers the worker should call on a timer; each starts an idempotent run (`late:<job>`, `eod:<day>`). `dto.py` has `board_view` (lanes, queue, alerts, surge flag) and `api.py` has `DispatchBody` and `start_dispatch`; the route is not mounted until the Postgres board and roster adapters exist. `fakes.seeded_day(seed)` makes a reproducible busy day for scheduler tests. The scenario harness gained a `world` event (a person acts on the board) and `<name>_has` expectations (listed entries must match, extras allowed).

Workflow `job_execution` (W4, `packages/workflows/northcrest_workflows/job_execution/`). One run per event on a job, chosen by `kind` in the payload; `route` skips the steps of every other path and fails loudly on an unknown kind. `execute`: `packet` (customer history without internal notes, equipment, likely parts from the symptom, warranty status), `stock_check` (a pickup suggestion for parts not on the truck, never an order), `on_site` (a technician task the app completes at check-out), `closeout_check` and `closeout_verify` (a job cannot close without before/after photos, a data-plate photo when there is equipment, the checklist for its trade and job type, the completion signature, no open hazard, an approved permit, a refrigerant log for refrigerant work, and recorded parts; a failed verify fails the run and leaves the job open), `report_draft` (a customer-readable draft that leaves out internal notes) and `report_confirm` (the technician confirms it), then equipment records, inventory and the invoicing request, which is blocked while billing is on hold, a callback is unapproved, or a dispute is open. Other kinds: `hazard` (page a supervisor, file a safety report, block close until resolved or acknowledged with a written signature), `declined` (needs signature and reason; the follow-up text is a draft behind `decline_gate`), `part_unavailable` (temporary-fix and ETA draft behind `part_gate`), `callback` (links the original job within 30 days, flags QA, holds billing; `callback_gate` approves billing it), `larger_problem` (estimate draft from the price book for W5, never sent), `refrigerant` (certification check, then a log entry), `merge_equipment` (`merge_gate`), `dispute` (sets the flag and suppresses the customer, so no automatic text goes out), `change_order` (over $250 needs `change_gate` and then the customer's signature for the exact new total before work), `permit`, `substitution`, `warranty_claim` (each behind its own gate), and `sync` (offline events replay in client-time order, a repeated id is ignored, a stale `base_version` is a conflict that keeps the server value and opens a task). `diagnosis`, `safety_verdict`, `red_tag` and `code_signoff` only open a task; the workflow has no automatic step that writes them. `techapp.py` holds the app request models (`AppAction` carries a client id, time and base version) and the closeout and packet views; `api.py` has `JobBody` and `start_job_flow` (route not mounted until the Postgres job desk exists).

Workflow `estimate_and_pricing` (W5, `packages/workflows/northcrest_workflows/estimate_and_pricing/`). One run per event, chosen by `kind`; `route` skips other paths. `pricebook.py` is the versioned price book (labor and cost rates, parts markup, trip fee, tax on parts, margin floor, flat-rate tasks with good/better/best); `edit` is owner-only and returns a new version while the old one stays. `build`: `prefill` (task matched from job notes; no match opens an estimator task and prices nothing), `build_options` (tiers, tax unless a certificate is on file, margin, validity up to 60 days), then the gates that apply: `send_gate` (over the tenant threshold), `discount_gate`, `margin_gate`, `financing_gate`, `custom_gate` (non-price-book lines), `validity_gate`; coverage (insurance or warranty) opens a billing review task first. `send_estimate` texts a template with a deposit link, then follow-ups at day 1, 3, 7 and 14 and expiry run as waits in the same run and stop once the estimate is decided. Other kinds: `customer_message` (competitor comparison goes to a person; a discount ask is logged and handed to a person; approval needs a yes plus the exact total, a bare "ok" gets a confirm-the-total text), `discount_request` (logged, then `discount_request_gate`, then a new version), `revise` (after the customer opened it: new version, old marked superseded, `revise_gate`), `cost_change` (a parts cost change is flagged and `requote_gate` approves a new draft; the sent price never changes on its own), `cancel` (a paid deposit needs `refund_gate`), `financing_denied` (fixed alternatives text and a human task), `pricebook_edit` (`pricebook_gate`, owner only), and commercial or multi-unit bids with permits (materials list only, human estimator). `dashboard.py` computes win rate by price band, average margin, discount frequency and tech close rate. `api.py` has `EstimateBody`, `start_estimate_flow` and `estimate_card` (no cost or margin); route not mounted until the Postgres estimate desk and price-book adapters exist.

Workflow `invoice_to_cash` (W6, `packages/workflows/northcrest_workflows/invoice_to_cash/`). One run per event, chosen by `kind`; `route` skips other paths and fails loudly on an unknown kind. `draft`: `job_check` (a job missing signature, photos or with an open hazard opens `blocked_task` and drafts nothing), `pre_check` (unknown tax jurisdiction or a tax-exempt claim without a certificate opens `tax_task`; a payer that requires a PO and has none opens `po_task`), `draft_invoice` (labor, parts, fees, tax on parts; compared with the signed estimate plus change orders, and any difference or a missing estimate is `diff_gate`), `send_invoice` (same day, payment link, net-30 for a third-party payer), reminders at day 3, 7 and 14 (soft, medium, firm; skipped when paid, disputed, stopped, on a holiday, or not yet due for net terms), then at day 30 `latefee_gate` and `escalate_gate`, and an escalation only opens a human collections task. Other kinds: `progress` (deposit or milestone invoice from the signed estimate), `payment` (idempotent posting; a repeated payment id is flagged and the refund waits at `refund_gate`; partial payments leave a balance; checks that do not match the balance or payer, and payments over the balance, are held for a human), `bank_deposit` (confidence-scored suggestions, posted only when exactly one is at or above 0.9), `edit` (after send needs `edit_gate` and makes a new version), `refund`, `credit`, `writeoff`, `plan` (each its own gate), `plan_charge` (declined card: fixed notice, retries after 1, 3 and 5 days, then a human decision), `vendor` (`vendor_gate`; a changed bank account opens a verification task and pays nothing), `batch` (`batch_gate`; disputed or stopped customers are skipped), `dispute` and `chargeback` (set the dispute flag, suppress the customer, human task or `chargeback_gate`), `notice` (deceased or bankruptcy: stops automation), `judgment` (tax, payroll, legal: task only) and `ar_report` (`kpis.py`: AR aging, 30-day collection forecast, days to invoice, days to cash, AR over 30, collection rate, write-off rate). `api.py` has `InvoiceBody` and `start_invoice_flow`; route not mounted until the Postgres invoice desk and payment adapters exist.

Workflow `recurring_revenue_and_reputation` (W7, `packages/workflows/northcrest_workflows/recurring_revenue_and_reputation/`). One run per event, chosen by `kind`; `route` skips other paths and fails loudly on an unknown kind. Every text goes through one `_send` that first asks the desk whether the customer is in a dispute, has an open callback, or said STOP, and then checks consent through `ConsentedTexts`, so a customer who is excluded after a campaign was approved is still skipped. `eligibility` offers the plan after a completed tune-up or install (a discounted offer needs `offer_gate`), `enroll` creates the plan, `renewal` reminds at 60, 30 and 7 days and stops once renewed or cancelled. `campaign` (seasonal or reactivation) builds a sorted segment from equipment age (10 years) and last service (330 days) or from two years without a job, holds itself at 90 percent schedule utilization, and needs `campaign_gate` (plus `segment_gate` above 200 customers) before sending. `timing` proposes the two lowest-volume months for a person to decide. Reviews: `review_request` sends a private satisfaction check only for paid jobs (it says reviews are welcome on any site and offers nothing for one), `review_response` sends the public review link for a score of 4 or 5 and opens a service-recovery task, with no link, for 3 or less; no one is stopped from reviewing and no one is rewarded. `review_reply` posts a template reply for 4 or 5 stars, gates 3 or fewer behind `reply_gate`, sends a safety or legal-threat review to an owner-only task with nothing drafted or posted, and drafts (never submits) a platform report for a suspected fake. Review replies are public posts, not texts to a person, so they use no consent check. `visit_check` proposes a time for an overdue plan visit and gates a goodwill credit (`credit_gate`), `moved` puts the plan on hold for a person, `cancel_exception`, `price_change` and `ad_spend` are each a gate, `stop` suppresses the customer in every channel at once, and `report` emits plan count, retention and monthly recurring revenue. `api.py` has `RecurringBody` and `start_recurring_flow`; route not mounted until the Postgres plan, campaign and review adapters exist.

Workflow `cash_inventory_compliance` (W8, `packages/workflows/northcrest_workflows/cash_inventory_compliance/`). One run per event, chosen by `kind`; `route` skips other paths and fails loudly on an unknown kind. This workflow sends no text or email to a customer, so it has no consent check: it alerts staff and drafts, and every action that spends or moves money is gated. It never moves money by itself. Cash: `forecast` (`rules.cash_forecast`: 13 weeks from AR with a lower collection rate for overdue invoices, plan revenue, new work times a monthly seasonality factor, bills, payroll and overhead; saved so it can be scored later; a shortfall alerts staff and opens `shortfall_task`, and a payroll-week shortfall is its own alert), `accuracy` (compares saved projections with actual net cash and labels the forecast reliable, fair or weak by mean absolute percentage error, with bias), `costing` (labor, parts, truck and overhead per job, margin per tech and job type, and a busy-but-not-profitable list), `offpeak` (cost actions proposed in the four slowest months, a person decides). Stock: `reorder` (from usage and lead time; a purchase order over $1,000 needs `po_gate`; parts from an unapproved vendor are not ordered), `price_check` (a 10 percent or larger cost jump proposes a price-book update behind `pricebook_gate`, owner only, never applied automatically), `shortage` (alternates proposed, `substitution_gate`), `stock_count` (a variance over 5 percent goes to an owner-only task and adjusts nothing), `writeoff` (`writeoff_gate`), `returns` (warranty return deadlines due within 7 days or missed). Money out: `bill` (a duplicate by vendor, number and amount, or a bill from an unapproved or blocked vendor, is held; otherwise `vendor_pay_gate`), `vendor_change` (a new vendor or changed bank details blocks the vendor, needs a recorded phone verification before `vendor_change_gate`, and changes nothing until approved), `payroll` (alerts if the forecast cannot cover it, then `payroll_gate`). Compliance: `credentials` (alerts once each at 90, 60 and 30 days and when expired), `assign` (a job type that needs a credential is blocked when it is missing or expired), `cred_expired` (pulls only the affected jobs, notifies staff, proposes replacement techs in a task), `exception` (`exception_gate`, owner only), `permit` (`permit_gate`), `permit_result` (a failed inspection or denied permit is linked to the job and puts the invoice on hold). `api.py` has `CashBody` and `start_cash_flow`; route not mounted until the Postgres cash, stock and credential adapters exist. The scenario registry in `engine/scenario.py` is now a list (`LIBRARY`) loaded by name.

Chained scenarios and audit. `tests/chain.py` runs several workflows on one clock, each on its own engine and fake world, and passes real outputs from stage to stage; `tests/test_chained_scenarios.py` has the five end-to-end chains and `tests/test_workflow_audit.py` audits every scenario of all eight workflows for gates, consent, self-approval and dry-run. Findings and known gaps are in `docs/architecture/workflow-audit.md`.

Live workflows. `lead_response` is the first domain workflow on Postgres. `lead_response/pg_adapters.py` implements its ports from tables the repo already has (contacts, leads, service_areas, events, texting settings, consent records, the push service); `engine/live.py` builds the engine for one signed-in company with `PostgresEngineStore`, `PostgresEngineTasks` and the action ledger, and each later workflow adds its adapters there. `apps/api/northcrest_api/engine_routes.py` serves `GET /v1/engine/runs|approvals|tasks`, `POST /v1/engine/approvals/{id}/decide`, `POST /v1/engine/runs/{id}/tasks/{step}/complete` and `POST /v1/engine/lead-response/runs`; office roles only, the tenant and role come from the session, and the engine itself decides who may answer a gate. The Approvals page shows a Workflows section (approvals with whether your role may answer, tasks, recent runs). Known gaps: no transcription provider (a voicemail with only a recording goes to a person), leads match by phone only (no street address is stored), hours are UTC until tenant time zones are wired, nothing starts a run from the SMS or call webhooks yet (the start route is called by staff or a later webhook), and no worker resumes timers. Consent: `ConsentRepository` now uses the newest decision (a later STOP ends a grant) and compares the last ten digits, so numbers stored as +1 and as ten digits are one number.

Live booking. `book_and_triage/pg_adapters.py` puts W2 on Postgres. A hold is an `appointments` row with status `held`, `hold_until` and `hold_run_id` (migration 0079); the table's existing no-overlap exclusion constraint makes two people unable to hold one slot, an expired hold is cancelled the next time that technician is held, and booking flips the row to `booked`. Reminders are rows in `booking_reminders` (unique per run and kind), sent by `Live.sweep()`, which `POST /v1/engine/sweep` calls until the worker runs it on a timer. `engine/live.py` now builds one `Live` object holding the engine and both workflows, with a context function chosen by the run's workflow. Known gaps: slots are generated (four two-hour windows a day for the next week, in UTC) because there is no availability table; technicians have no zone or license columns, so a license is a `license:<name>` entry in `skills` and every technician serves every service area; fees come from the tenant's `fees` setting or the defaults; fee and payer records are saved as events until invoices can take them; a booked appointment is not yet linked to a contact or job.

Live dispatch. `dispatch_and_schedule/pg_adapters.py` puts W3 on Postgres. Migration 0080 adds what the scorer needs: technician licenses, zones, zone, level, supervisor, shift, GPS zone, confidence and time, equipment; job service, skill, license, zone, trainee flag, required equipment, flags, extra technicians and check-in time; and lets an appointment have no technician when a job is un-assigned. `PgBoard` reads a job with its appointment and customer, `assign` sets the job's technician(s) and moves the appointment, `defer` cancels the appointment, and `PgRoster` builds each technician's day from the same rows, so the board and the scorer see one calendar. `Live.sweep()` now also starts one `late` run per assigned job that is past its start plus the grace period with no check-in (the trigger key makes it one run per job). Known gaps: drive times come from the tenant's `drive_matrix` setting (default 30 minutes), "known customers" is not tracked, nothing updates a technician's zone or GPS yet, days are read in UTC, a trip fee is saved as an event, and an assignment whose appointment overlaps another for that technician is refused by the existing no-overlap constraint rather than scored around.

Live job execution. `job_execution/pg_adapters.py` puts W4 on Postgres through one `PgDesk`. Migration 0081 adds `job_work` (one row per job holding what the technician app records: photos, checklist, signatures, notes, parts used, flags), `job_records` (an append-only book of everything else the workflow writes, unique on kind and key so a retried step never writes twice) and `truck_stock`. The app contract in `techapp.py` is now a route, `POST /v1/engine/jobs/actions/{kind}`, where the client id makes a replayed action a no-op; technicians may call it, may start a job run, and may list and finish only the tasks assigned to technicians (everything else on the engine routes stays office-only). Closing a job sets `jobs.status` to `completed`. Known gaps: there is no equipment or inventory table, so equipment changes and inventory adjustments are records, not applied to a count; the price book, part arrival times and temporary fixes come from tenant settings; an invoice request is a record the invoicing workflow does not read yet; certifications are the technician's `licenses`; photos are references, not uploaded files; a technician can act on any job (not only their own) until job ownership is checked in the route.

Live estimates. `estimate_and_pricing/pg_adapters.py` puts W5 on Postgres through one `PgEstimates` desk. An estimate is a `quotes` row: status, total and contact are real columns and the rest (good/better/best options, deposit, link, selected tier) is in `quotes.doc`; migration 0082 adds `doc`, `version`, `supersedes`, `valid_until` and `book_version`. A revision or an approved discount is a new quote pointing at the old one, and the old one is kept and marked superseded; the same key never makes two versions. The price book is versioned per company in `price_books`, and a company with none uses the default book. Refunds and discount requests are rows in `job_records`. `Live.sweep()` now also expires open estimates past their date. Known gaps: there is no customer-facing estimate page, so the estimate and deposit links point at the public base URL but nothing serves them and a customer's acceptance cannot arrive by link; a deposit refund is a record, not money moved; a customer's tax-exempt certificate is not stored; the existing quote screens do not read `doc` yet; nothing routes an inbound customer text to a `reply` run yet.

Live invoices. `invoice_to_cash/pg_adapters.py` puts W6 on Postgres through one `PgLedger` desk. An invoice is an `invoices` row: status, total, balance, due date, sent and paid times, contact and job are real columns and the rest (lines, bill-to, terms, paid amount) is in `invoices.doc` (migration 0083, which also adds `version`, `supersedes` and `vendors.bank_account_ref`). A payment is a `payments` row keyed by the payer's payment id, so the same payment never posts twice; a payment that is too large or from the wrong payer is held as a record. A revision after sending is a new invoice pointing at the old one. Credits, late fees, write-offs and payment plans change the ledger only and are keyed so a retry cannot repeat them. Nothing moves real money: charging a card, refunding and paying a vendor raise `NotConnected`, so an approved step fails where a person can see it. Known gaps: a job's labor, parts and fees come from `job_work.data` (nothing prices them from the catalog yet); the signed estimate is an accepted quote and a change order adds its amount; tax jurisdiction and exempt certificates are not stored (everyone is "home"); the tax rate and holidays come from tenant settings; the invoice and update-card links point at the public base URL but nothing serves them; bank-deposit matching and recurring-plan runs have no trigger yet; the existing invoice screens do not read `doc`.
