# ADR 0026: One harness library, and a module per flow

Date: 2026-12-15
Status: Proposed. Arnold approved the bucket rules below on 2026-12-15. This record still does not deploy, and it does not by itself change product code. The node canvas named later in this record was cancelled the same day. See [Agent personas and avatars](../requirements/agent-personas-and-avatars.md). That cancellation does not change the harness placement.

## Context

Arnold asked where the agent harness should live, and how each of F1–F23 should use it. A harness here is the runtime around a model: the loop, the tool registry and its permissions, autonomy and approval, memory and context, retries and timeouts, observability, evals, and tenant scope.

What already exists, and what staging actually runs:

- The desk (`apps/admin-web`) and the API (`apps/api`) are the Railway services in project `northcrest-staging`. `apps/brain`, `apps/voice-gateway`, and `apps/worker` are in the repo and are not deployed there. `apps/brain` is a registration import. Its module docstring says the API process hosts the graphs. The voice gateway is a TypeScript process with no database. Its delegate target defaults to the API. The worker claims outbox rows and marks them sent. It does not call a port yet.
- [ADR 0001](0001-modular-monolith.md) puts the API and the brain in one process, the worker as a second entry point of the same code, and the voice gateway as a thin edge.
- [ADR 0004](0004-langgraph-brain-and-voice-gateway.md) makes LangGraph the journey and the OpenAI realtime SDK the speaker. Scoring, prices, consent, and booking conflicts are domain code. The speed-to-lead webhook does not call a model.
- [ADR 0005](0005-tenant-from-trusted-session.md) sets the tenant from the staff session, the dialed number, or a verified channel key. A body, a customer, or a model does not.
- [ADR 0007](0007-postgres-outbox-no-redis.md) stores side effects and timers in Postgres. There is no Redis.
- [ADR 0023](0023-langgraph-workflow-nodes.md) runs F1. F2–F23 are registered and not runnable. The canvas executor is a chain. It rejects cycles. Run rows are the record. F23's graph is not executed.
- [ADR 0024](0024-workflow-module-entitlements.md) lets only the platform admin turn F2–F23 on, per tenant.
- [ADR 0025](0025-workflow-spec.md) makes `WorkflowSpec` the one document. On speed-to-lead, step `a4` is `autonomy: auto`, `sends: template`, and only after step `d2` (emergency keywords) is `clear`. Step `a3` is `autonomy: ask`, `sends: model`. `NodePolicy` rejects a model send that is not Ask, and rejects Auto unless the step sends a template after a check that is on the same spec.
- The desk already shows a fourth radio, `agent`, with the line "This step acts on its own." The policy object allows the word. Nothing in the runner starts a tool loop from it.
- The Personal Assistant Agent ([ADR 0015](0015-personal-assistant-agent.md)) already has its own LangGraph turn in `packages/assistant`. It is desk chat. It is not one of F1–F23.
- Search that exists today is Postgres `tsvector` on catalog items, contacts, leads, messages, jobs, and quotes ([ADR 0013](0013-postgres-system-of-record.md)). There is no pgvector column and no graph index.
- The hosting budget in the architecture is about $100–$300 a month. Token rates in governance default to zero so a vendor price is not invented. The monthly cost cap defaults to 100.00 until an owner sets another. Numeric revenue targets are not set. Money rankings below are relative, not a forecast.

The follow-ups in [docs/ux-roadmap.md](../ux-roadmap.md) (agent-pattern picker, semantic memory, knowledge-graph retrieval, fan-out) stay later items. They are not this runtime.

## Arnold's approved buckets

These rules replace the earlier "almost no model" reading where they differ. The tables below are updated to match.

- A real tool-using agent exists for three roles only: the Voice Receptionist (F3), the Personal Assistant Agent (desk chat, not an F-flow), and Sales Follow-up conversations (an open customer reply on the follow-up loop). Everything else is a script, one wording call, or one RAG answer.
- Speed-to-lead (F2) is a deterministic chain, plus the emergency-keyword check, plus one model call that only writes reply wording. The first-touch template auto-sends after that check is clear. An AI-written reply stays in Ask until a person approves it. This matches ADR 0025.
- Scheduling, invoicing, reminders, and routing are deterministic scripts. No model. That covers F1, F4, F5, F6, F7, F8, F9, F10, and F11, and the same rule is applied to the other scripted flows named in the table.
- FAQ and knowledge answers are pgvector retrieval plus one model call. Not a tool loop. Not GraphRAG.
- GraphRAG is not used. Relationships that already have foreign keys stay in Postgres.

Where this record disagrees with a looser reading, the disagreement is stated in "Where this can be wrong" and the approved rule is the one implemented.

## Decision

Ship **one Python harness package**, `packages/harness`, **hosted by the API process**. The worker imports that same package when it drains due work. The voice gateway does not import it. `apps/brain` stays a library inside the API image and does not become a Railway service.

Per-flow behavior is a **feature module** under `packages/workflows`. The module owns the steps, the port allow-list, and which step ids may call the model once. The harness owns the gate, the registry, the context cut, the retry budget, the trace, and the tenant read. A module does not grow its own loop.

The desk's `agent` autonomy does not start a loop. The harness refuses `autonomy: agent` on every F1–F23 step until a module's code lists that step id. No module in this proposal lists one. A tenant spec cannot add a port, cannot set a model send to Auto, and cannot turn a scripted step into a tool loop. It can make an automatic template wait for a person (`ask` or `manual`). It cannot make a manual step send on its own.

`manual` is the stored word for what this question called **off**: no model, and no unattended customer send. `auto` is a template after its named check. `ask` is one draft that waits. `agent` is reserved and refused.

### What the harness is

Each class does one thing. Construction happens in the API (and in the worker entry point). A step receives the ports it is allowed to call. It does not build a client.

| Class | Responsibility |
|---|---|
| `TenantScope` | Reads `app.tenant_id` for this transaction. The signature takes no tenant id. A tenant id on a body or a model argument is ignored. |
| `AutonomyGate` | Applies `NodePolicy`. Auto only for a template whose `after_node` already returned `after_result`. A model send stays in Ask. `agent` is refused unless that step id is in the module's code list. |
| `ToolRegistry` | The tools for one step: the intersection of the catalog ports, the module allow-list, and the single port on that step. |
| `ContextWindow` | Builds the prompt slice from the module's `MemoryMap`. Drops every other field. |
| `SingleCall` | One `ModelPort` call, schema-checked. It does not send, book, price, or call a second tool. Used by F2's wording step and by the FAQ answer. |
| `RetryBudget` | The F23 rule: classify the typed error, back off 2s, 8s, 30s, same idempotency key, three tries, then dead-letter. It does not run F23's diagram. Booking, payment, and emergency failures also open an F22 task. |
| `RunObserver` | Trace id, flow, node, duration, token count, tenant from the session setting. No message body. |
| `EvalHook` | Records the fixture id for the rubric in `docs/agents/EVALUATION.md`. It does not grade with a model on the request path. |

The Personal Assistant keeps `packages/assistant` until a later ADR moves it. This package does not absorb that graph in the first code change.

### Buckets

Each flow is exactly one of these. The simplest bucket that does the job is the one used.

1. A deterministic script or chain. No LLM.
2. That script, plus **one** model call that classifies, extracts, or drafts. No tool loop.
3. Retrieval over unstructured chunks, then one model call. pgvector, if it is ever added.
4. GraphRAG. A graph of extracted entities, walked at retrieval time.
5. A full agent. The model picks tools and loops inside the harness.
6. A hybrid. A scripted backbone with named agent steps inside it.

Counts: **20 in bucket 1, F2 alone in bucket 2, the knowledge-answer module in bucket 3, F3 in bucket 5, F13's open reply in bucket 6, and nothing in bucket 4.** The Personal Assistant is bucket 5 and is not an F-flow.

GraphRAG stays unused. Customer, job, invoice, technician, and consent are foreign keys under row-level security. A graph index would copy those links without that security.

pgvector is the FAQ path Arnold approved. It retrieves `knowledge_articles` chunks for this tenant, then one model call answers from those chunks only. It is not the memory of jobs or invoices. Those stay SQL. The embedder in tests and in staging is a deterministic local function, so a missing API key never calls a paid model and never sends mail.

A tool loop is allowed only for the three approved agents. The desk's `agent` radio does not grant it to any other step. A saved spec that sets `agent` on F2, F5, or F10 fails closed.

### Placement

| Flow | What it does | Bucket | Where it runs | Trigger | Autonomy | Latency | Money |
|---|---|---|---|---|---|---|---|
| F1 | One tenant-scoped lead from any source. Unknown tenant stops. Duplicate merges. | 1 | API request | Webhook, form, call, referral | manual | Ack on the request | High, as the pipe. Already runs. |
| F2 | First reply. Ack now, send the template from the worker. Emergency words go to F22. | 2 | API ack, worker send | Handoff from F1 | `a4` auto template after `d2` is clear. `a3` ask. Else manual. | Ack under 1s. Template inside 60s. The draft is not on the webhook. | High conversion. First money module. |
| F3 | Voice Receptionist. Speaks, listens, and may call the approved tools. Booking, price, and payment stay scripted handoffs. | 5 | Voice gateway speaks. The agent loop runs in the API. | Inbound call | agent, with a fixed tool list. Sends stay mocked. | One spoken turn. The loop is capped. | High conversion. Gateway is not a new Railway service. |
| F4 | Score 0–100 in `LeadScorer`. Tier A/B book. Tier C is nurtured. | 1 | API | Reply, or an F1 re-score | manual | Same turn as the reply | High conversion. An LLM scorer would be the wrong model. |
| F5 | Offer three slots. Hold under the exclusion constraint. Calendar write goes to the outbox. | 1 | API hold, worker calendar write | Tier A/B, or a reschedule | manual. Confirmation template is auto only after the hold and F19. | Hold on the request | High. A booked job is the unit of work. |
| F6 | T-24h, T-2h, T+15m. A reply is confirm, reschedule, cancel, stop, a slot number, or a rating. Ambiguous is a clarification, not a yes. | 1 | Worker | Appointment created | Template auto after F19. Parse is manual. | The clocks above | Medium. Protects the booking. |
| F7 | Lines are `{sku, qty}` from the form. The server prices them. Over the threshold, the owner decides. | 1 | API, then a staff interrupt | A quote form | manual. No model. | Staff turn. The interrupt can wait hours. | High. The quote is the sale. |
| F8 | Send the link, chase, capture acceptance, take the deposit. | 1 | API, worker chases | Approved quote | Chase templates auto after F19. Payment failures stay manual at the third miss (F22). | Send after approval. Chases at 48h, day 5, day 9. Expiry 14 days. | High cash. The deposit. |
| F9 | Match a technician by skill, area, and window. A person handles parts and a widened search. | 1 | API match, worker notify | Deposit paid, or no deposit required | manual. ETA template auto after F19. | Minutes. Emergency preempts. | High. An unassigned job does not get done. |
| F10 | Close the job, credit the deposit, compute tax from tenant config, send the invoice. | 1 | API | Technician completes the job | manual. Invoice template auto after sign-off and F19. Change-order lines need the customer's yes. | When the job closes | High cash. Creates the receivable. |
| F11 | Retry a declined card, then the reminder ladder. The owner writes off or sends to collections. | 1 | Worker | Balance due from F10 | Reminder templates auto after F19. Write-off and collections are manual. | Days 1, 3, 5, then day 3, 7, and 14 | High cash. Collects the balance. |
| F12 | Private rating first. 4 or 5 may get the public link. Below 4 goes to the owner. | 1 | Worker | Paid job | Template auto after F19. The branch is the number. | Ask after 2 hours. Recovery call within 4 hours. | Medium. Reputation, then F14. |
| F13 | Sales follow-up. Clocks and eligibility are a script. An open reply is the follow-up agent. | 6 | API. Timers are rows, not a new service. | Tier C, cancel, no-show, lost quote, or a customer reply | Script auto for templates after F19. Agent only for an open reply. | Daily scan for the script. The agent is one capped loop. | Medium. Repeat work. |
| F14 | Ask a happy customer. A paid referred job can record a credit. | 1 | Worker, then F1 for the new lead | Happy rating, program on | Template auto after F19. Reward copy stays the legal placeholder. | When the referred job is paid | Medium. |
| F15 | Owner supplies the offer and the cap. Nothing launches until the owner says so. | 1 | API, staff approval | Monthly or seasonal plan. Phase 2. | manual. Launch is `launch_ad`, which the verifier holds for a person. | Weekly review. Launch waits. | Phase 2. This one can spend ad budget. |
| F16 | Reconcile, preview payroll, remind on filing dates. A person submits and files. | 1 | Worker | Daily sync. Phase 2. | manual | Daily, quiet hours | Phase 2. An automated payment here is the risk. |
| F17 | A person writes the post. The module tracks the checklist. A person hires. The roster update follows a 30-day review. | 1 | API | Approved hiring need. Phase 2. | manual. No model. | A sitting, not a phone turn | Phase 2. Low direct cash. |
| F18 | Create the tenant, prove isolation, import the profile, and refuse go-live until the test call passes. | 1 | API | Signed client. Platform admin. | manual | A sitting. Go-live is blocked on the isolation test. | Platform. One-time. |
| F19 | Consent, quiet hours, do-not-contact, recording flag. Every outbound enters here. | 1 | Inline, in the send port, before it returns | Any SMS, email, or call | manual. A tenant cannot turn the gate off. | Same turn as the send | Compliance. The cost of skipping it is the product. |
| F20 | Verify, honor a hold, export, or delete. The audit row has no contact columns. | 1 | API, staff confirm | Deletion or export request | manual | Ack inside 24 hours. The 30-day clock. Export link expires in 7 days. | Compliance. |
| F21 | Nightly and Monday counts, exceptions, and a ten-line digest from those figures. | 1 | Worker | 18:00 tenant local, Monday 07:00 | manual. The urgent alert is a template. | Those clocks. Unacked urgent work escalates in 30 minutes. | Low direct cash. Owner attention. |
| F22 | Stop the model, open a task, and transfer a live call from the rota the brain returns. | 1 | API, voice gateway only places the transfer it is given | Any handoff | manual | Same turn. Whisper capped at 20 seconds. | Safety. Required before F2's emergency path. |
| F23 | Classify a typed error, retry, or dead-letter. | 1 | Inside `RetryBudget`, on the worker | A failed port call | manual | 2s, 8s, 30s. Three tries. | Safety. Keeps a retry from becoming a second charge. |

One line each, including where an agent would be the wrong tool:

| Flow | Why this bucket |
|---|---|
| F1 | Bucket 1. Resolving the tenant or merging the lead in a model would break ADR 0005. |
| F2 | Bucket 2. The money path is the template. `a3` is one Ask draft and cannot send. A tool loop on the webhook misses the 60-second budget and can skip `d2`. |
| F3 | Bucket 5, because Arnold approved the Voice Receptionist as a real agent. The loop's tools are read-snapshot, search-knowledge, and confirm-slot. Book, price, and pay are handoffs to the scripts. I would still refuse a loop that holds those tools. |
| F4 | Bucket 1. The factors and the thresholds are `LeadScorer` and tenant config. A model score is not auditable. |
| F5 | Bucket 1. The hold is the exclusion constraint. A model must not invent a third time. |
| F6 | Bucket 1. The charter treats an ambiguous reply as a clarification, not as a yes. A classifier will sometimes hear yes. |
| F7 | Bucket 1. Arnold kept invoicing and the quote path free of a model. The form submits `{sku, qty}` and the pricer types every cent. Free-text notes wait for a person to pick the SKU. An extract call would be easier and can pick a real but wrong SKU, so it stays out. |
| F8 | Bucket 1. Chases are clocks and a link. An agent that "handles the objection" will negotiate the price. The objection is logged for a person, then F7 or lost. |
| F9 | Bucket 1. Skill, area, and window are a query. A model match can ignore a skill. |
| F10 | Bucket 1. Tax and the deposit credit are the invoice row. The change order is catalog lines the customer accepts. A model total is forbidden. |
| F11 | Bucket 1. The ladder is dates. The agent does not write off money and does not choose a collections agency. |
| F12 | Bucket 1. The branch is a number. A model must not post a rating under 4 to a public site. |
| F13 | Bucket 6. The daily scan, consent check, and plan price are a script. An open reply is the Sales Follow-up agent. A loop that also sets the price or the eligibility flag would be the wrong reading of that approval. |
| F14 | Bucket 1. The code, the duplicate check, and the paid-job credit are rows. Reward sentences stay the legal placeholder. |
| F15 | Bucket 1. The owner writes the offer. A draft model was in an earlier pass of this ADR. Arnold limited model calls to speed-to-lead wording, FAQ answers, and the three agents, so the draft call is removed. The trade-off is a plainer campaign until he asks for that call back. |
| F16 | Bucket 1. Variance over the threshold waits for the owner. A narrative model can invent a figure a person then files. |
| F17 | Bucket 1. The checklist is a script and a person hires. A draft model for the job post was in an earlier pass. It is removed under the same limit as F15. The background-check sentence stays the legal placeholder either way. |
| F18 | Bucket 1. Go-live is the isolation test. An agent that marks the flag is how a second tenant shares a phone number. |
| F19 | Bucket 1. Consent is a flag. This is the worst place to put a model. |
| F20 | Bucket 1. Eval S12 fails if a deletion ask deletes from the chat turn. The model does not get a delete tool. |
| F21 | Bucket 1. The ten lines are a template over the count query, so the digest cannot add a cause the query did not return. |
| F22 | Bucket 1. The whisper is slots, reason code, and contact id. A paraphrase can drop the emergency flag. |
| F23 | Bucket 1. The port returns a typed error. The charter forbids classifying from a substring, which includes a model reading the message. |

### Memory

Shared shape, for every flow:

- **Context window.** The business snapshot, this contact's consent flags, and the confirmed slots for this turn. Capped. Redacted before a vendor model sees it. Other contacts, other threads, credentials, and card data never enter it.
- **Short-term.** The conversation row: active flow, counters, `handoff_state`, and the slots. It lasts until F20 or until a retention period Arnold and counsel set. v1 does not advertise a retention promise.
- **Long-term structured.** Postgres rows for this tenant, read by the step that needs one of them. Repositories use the session setting. They do not take a tenant id argument.
- **Semantic.** None. `assistant_memories` belongs to the desk assistant, and its learning loop is a later phase. Workflow modules do not write it. pgvector is not installed.
- **Episodic.** `events` and `audit_log` store ids and reason codes. `workflow_run_steps` store the step input and output for that run. Traces do not store message bodies. `messages` keeps the body for the staff inbox, and a later prompt does not paste that inbox in.

Balance: the prompt gets the snapshot and the current utterance or the current note. Retrieval is a SQL primary key or a `tsvector` lookup with a limit. Nothing is retrieved from a vector index or a graph.

| Flow | Window | Thread | SQL | Semantic | Episodic | What the prompt gets | Tokens and latency |
|---|---|---|---|---|---|---|---|
| F1 | None | New row only if a live call continues | `contacts`, `leads` by external id, phone, or email | None | `lead.created` or rejected | Nothing | Zero tokens. Request ack. |
| F2 | Name, service, keyword list | Touch count | `leads`, `contacts`, `consent_records` | None. The template is a row. | Message id, not the body, in the trace | The three fields, and only if `a3` runs | Zero on the auto path. One short draft in Ask, off the webhook. |
| F3 | Snapshot plus slots so far | This call's slots and counters | Contact and open appointment, after the script asks | None. Articles stay in the snapshot. | Call outcome. No audio while recording is off. | Snapshot and the current utterance | One small JSON extract per turn when a key exists. Zero on the mock. Voice minutes dominate cost. |
| F4 | The five factors, if they are not already columns | Score and tier | `leads`, `service_areas` | None | Score event, reasons as codes | Nothing | Zero tokens. |
| F5 | Offered slot ids | The hold id | `technicians`, `appointments` | None | Hold and conflict | Nothing | Zero tokens. Hold on the request. |
| F6 | None | Which nudge fired | `appointments`, `consent_records` | None | Reply code, not a transcript dump | Nothing. The reply is matched in code. | Zero tokens. SMS is the meter. |
| F7 | Catalog candidates from `tsvector`, capped, plus the note | Quote status | `catalog_items`, `quotes`, `quote_lines` | None | Line ids and the pricer's cents | Note plus candidate SKUs, only on the prose path | One call, skipped when lines already exist. Staff turn. |
| F8 | None | Chase count | `quotes`, `payments` | None | Link id, payment status | Nothing | Zero tokens. |
| F9 | None | Job id | `jobs`, `technicians`, `appointments` | None | Assignment id | Nothing | Zero tokens. |
| F10 | None | Job close state | `jobs`, `invoices`, `quote_lines`, `payments` | None | Invoice id | Nothing | Zero tokens. |
| F11 | None | Ladder day | `invoices`, `payments`, `consent_records` | None | Attempt count and the idempotency key | Nothing | Zero tokens. SMS and, on day 7, a call attempt. |
| F12 | None | Rating asked or not | `reviews`, `invoices`, `consent_records` | None | Rating number, never a public post of a low score | Nothing | Zero tokens. |
| F13 | None | Plan and strike count | `jobs`, `consent_records`, `scheduled_work` | None | Send or pause | Nothing | Zero tokens. |
| F14 | None | Code issued | `referral_codes`, `leads`, `payments` | None | Credit id | Nothing | Zero tokens. |
| F15 | Owner's offer, cap, catalog summary | Draft waiting | A campaign row added in that phase-2 PR. It does not exist yet. | None | Approval id | The offer and the cap. Not the whole CRM. | One draft, owner-triggered. Phase 2. |
| F16 | None | Open exception | `invoices`, `payments`, `jobs`. Payroll rows are a later table. | None | Variance code | Nothing | Zero tokens. |
| F17 | The approved role description | Draft waiting | `technicians` only after a person passes the 30-day review | None | Checklist id | The role text. Not resumes. | One draft. Phase 2. |
| F18 | None | Checklist cursor | `tenants`, `users`, `phone_numbers`, `catalog_items` | None | Isolation pass or fail | Nothing | Zero tokens. |
| F19 | None | Defer-until time | `consent_records`, `business_hours` | None | Allow, defer, or block. No body. | Nothing | Zero tokens. Inline. |
| F20 | None | Request id and clock | `deletion_requests`, then the tables the script lists | None | Audit row with no contact columns | Nothing | Zero tokens. |
| F21 | The count JSON | Digest message id | Aggregates from leads, appointments, quotes, invoices, escalations | None | Digest id | Nothing. The template is filled from the JSON. | Zero tokens. One tenant, two clocks. |
| F22 | Slots and the reason code | `handoff_state = human` | `escalation_tasks`, on-call on the tenant | None | Task id | Nothing | Zero tokens. |
| F23 | None | Attempt count | `outbox`, `workflow_run_steps` | None | Dead-letter id | Nothing | Zero tokens. Sleep sits outside the database connection. |

### Shared memory architecture

One map, implemented by `ContextWindow` and `MemoryMap`, not by each flow inventing a store.

The prompt receives the snapshot and the current input the step is allowed to see. SQL is the memory of record for customers, jobs, money, and consent. The thread is the memory of the conversation in progress. Episodic logs are how an operator reconstructs a run without rereading a transcript into the next prompt. Semantic memory and GraphRAG are absent until a later ADR, and the bar for that ADR is a failed eval, a corpus that no longer fits the snapshot, and a retrieval filter that is the same row-level security as the tables.

`assistant_memories` stays on the desk assistant. A workflow that writes preferences there would mix staff chat with customer fact.

### Module template

A flow module is domain plus application. Infrastructure stays in `packages/adapters` and `packages/db`. The API process is the only composition root that binds a port to an adapter. The worker uses that same binding for due work. Nesting stays at two levels: the feature package, then the class.

Python, the module of record:

```text
packages/workflows/northcrest_workflows/f2/
  module.py      FeatureModule. Registers the spec key, the steps, the ports, and the call ids.
  decisions.py   Pure labels. No port, no clock, no model.
  actions.py     One class per scripted step. One port call. Returns a schema.
  draft.py       Present only for a bucket-2 flow. One ModelPort call. Does not send.
  schemas.py     Pydantic command and result.
  memory.py      MemoryMap. Names snapshot fields, thread keys, and tables. Does not query.
packages/ports/  Protocol per capability. The module imports protocols, never adapters.
packages/adapters/  Mock now. Vendor later, same protocol, wired in the API.
tests/workflows/f2/
  test_decisions.py
  test_actions.py
  test_draft_cannot_send.py
```

`f1/` already follows the feature folder. Later flows copy that shape. They do not each invent a framework.

```python
class FeatureModule:
    """Registers this flow. It does not run a step."""

    key: str
    spec_key: str

    def bind(self, harness: HarnessRegistry) -> None:
        harness.module(self.key, self.spec_key, self.steps(), self.ports(), self.call_ids())

    def steps(self) -> tuple[Step, ...]:
        raise NotImplementedError

    def ports(self) -> tuple[str, ...]:
        raise NotImplementedError

    def call_ids(self) -> tuple[str, ...]:
        return ()


class EmergencyCheck:
    """Pure. Returns clear or emergency from the tenant keyword list."""

    def label(self, text: str, keywords: tuple[str, ...]) -> str:
        if any(word in text.casefold() for word in keywords):
            return "emergency"
        return "clear"
```

`call_ids` defaults to empty. A bucket-1 module does not override it. `SingleCall` refuses a step id that is not in that tuple. `AutonomyGate` still requires `sends: model` and `autonomy: ask` for that id.

The spec is loaded from `workflow_spec_versions` for the session tenant. The module's `ports()` and `call_ids()` are code. The harness intersects them with the saved policy. A spec that names a port the module did not list fails the run. Activate already rejects a step the engine cannot run. This is the same rule at execution time.

TypeScript is the edge, not a second engine. The desk renders the spec. The voice gateway speaks and delegates. Neither one scores, prices, or sends except by asking the API.

```typescript
export type Autonomy = "manual" | "ask" | "agent" | "auto";

export class BrainDelegate {
  constructor(private readonly brainUrl: string) {}

  async ask(body: DelegateRequest): Promise<DelegateResult> {
    const response = await fetch(`${this.brainUrl}/v1/delegate`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      return { spoken: "", handoff: "unavailable" };
    }
    return (await response.json()) as DelegateResult;
  }
}
```

`BrainDelegate` carries no database URL and no tool list. F3 is the only flow with TypeScript behavior, and that behavior is the slot script plus this call. Every other flow's TypeScript surface is the existing canvas, which edits `WorkflowSpec` and does not execute it. The gateway today answers its own `/delegate` with a mock sentence and a health check against the API. The class above is the proposed client. That route is not in the API yet.

Tests that land with each module: pure decisions with no I/O, scripted steps against a fake port, and a policy test that a model send cannot be Auto, that `agent` is refused, and that a port outside the allow-list is refused. Two-tenant isolation stays in the existing RLS suite. Evals for a bucket-2 step use the rubric's safety rows and a fixture, not a live vendor.

### Per-flow modules

Ports named below that are not in `packages/ports/northcrest_ports/protocols.py` today (`EmailPort`, `KnowledgePort`, `SchedulerPort`, `TelephonyPort`, `PaymentsPort`, `GeoPort`, and the phase-2 ports) are added as a Protocol and a mock adapter in that flow's PR. The catalog row is the allow-list. A flow does not receive a port from a neighbor.

Diagrams for the three money modules are the proposed shape. They are not a trace of running code. F2 wins the lead, F8 takes the deposit, and F11 collects the balance. F10 creates the invoice F11 collects, and F5 creates the job. Those two are the next money modules and follow the same scripted pattern, so they do not get a fourth picture.

#### F1 Lead capture and routing

Bucket 1. Folder `packages/workflows/northcrest_workflows/f1/` already runs.

- Ports: `LeadSourcePort`, `TenancyPort`, `CrmPort`, `ConsentPort`, `NotifyPort`.
- Adapters: the in-memory ports in `f1/memory.py` for tests, and the database ports in `f1/db_ports.py` for a run. No vendor.
- Steps: all scripted. Normalize, resolve, reject, merge or create, hand off. No `call_ids`.
- Memory: `contacts`, `leads`. No prompt.
- Handoff names F2, F3, or F4. It does not start that module. ADR 0023 stands.

#### F2 Speed-to-lead

Bucket 2. Folder `f2/`. First money module.

- Ports: `SmsPort`, `EmailPort`, `SchedulerPort`, `KnowledgePort` for the template row, `ConsentPort` through F19, `ModelPort` for `a3` only.
- Adapters: mock SMS and email. Twilio, Telnyx, or the email vendor later, same protocols. `ModelPort` is the mock when no key is set.
- Scripted: ack, after-hours branch, `EmergencyCheck` (`d2`), template fill, nurture timer, three-touch stop, retry then email. Single call: `ReplyDraft` on `a3`, Ask, no send.
- Tables: `leads`, `contacts`, `consent_records`, `messages`, `scheduled_work`, `outbox`, `workflow_runs`, `workflow_run_steps`.

```mermaid
flowchart TD
  ack["API: ack under 1s and write scheduled_work"] --> hours{"after hours?"}
  hours -->|yes| later["Script: after-hours template, callback at next open"]
  hours -->|no| draft["a3: one draft, Ask, does not send"]
  later --> emerg{"d2 emergency keywords"}
  draft --> emerg
  emerg -->|hit| human["F22 task, no casual reply"]
  emerg -->|clear| send["a4: template auto, F19, worker sends inside 60s"]
  send --> replied{"lead replied?"}
  replied -->|yes| qual["Handoff F4"]
  replied -->|no| nurture["24h timer, one nudge, stop at 3, then F13"]
```

#### F3 Inbound call

Bucket 5. The agent loop runs in the API. TypeScript in `apps/voice-gateway` only speaks and delegates. It is not a new service.

- Ports on the API: `TenancyPort`, `CrmPort`, `GeoPort`, `KnowledgePort` as the snapshot, `TelephonyPort` only to return the transfer the script already chose.
- Adapters: mock telephony. The realtime SDK, when a key exists, speaks the line the API returns. It is not given tools.
- Scripted: greeting, disclosure, area check, human request, verification (two facts, two tries), emergency to F9 or F22. Single call: extract the current slot from the utterance. The mock simulator can skip that call when the inbox already sends structured slots.
- Tables: `conversations`, `messages`, `contacts`, `phone_numbers`. Recording stays off while the disclosure is the placeholder.

#### F4 Qualification and scoring

Bucket 1. Folder `f4/`.

- Ports: `CrmPort`, `GeoPort`, `NotifyPort`, `SmsPort`, `EmailPort`.
- Adapters: mocks. `LeadScorer` in `packages/core-domain` is domain, not an adapter.
- Steps: all scripted. Missing slots produce at most two template questions that name the field. No `call_ids`.
- Tables: `leads`, `service_areas`, `contacts`.

#### F5 Booking and scheduling

Bucket 1. Folder `f5/`.

- Ports: `CalendarPort`, `FieldPort`, `SchedulerPort`, `SmsPort`.
- Adapters: mock calendar. A Google or Cal.com adapter is later and must still pass the exclusion constraint.
- Steps: offer, hold, release on conflict, create the appointment, outbox the calendar write. Three failed writes hand off to F23's budget, which opens F22 because a booking is affected.
- Tables: `appointments`, `jobs`, `technicians`, `outbox`.

#### F6 Reminders and no-show

Bucket 1. Folder `f6/`.

- Ports: `CalendarPort`, `SchedulerPort`, `SmsPort`, `TelephonyPort`.
- Adapters: mocks.
- Steps: schedule T-24h and T-2h, parse a closed label set, flag no-show at T+15m. No model. Fee language stays the placeholder, so the message does not state a fee.
- Tables: `appointments`, `scheduled_work`, `consent_records`, `messages`.

#### F7 Quote build and approval

Bucket 1. Folder `f7/`. No model. The form supplies `{sku, qty}`.

- Ports: `CatalogPort`, `CrmPort`, `DocPort`, `FieldPort`, `NotifyPort`, `ModelPort` for the prose path only.
- Adapters: mock catalog and documents. The pricer is domain.
- Scripted: bounds check, margin floor, approval interrupt, proposal after approval. Unknown SKU repairs once, then the owner. There is no extract call.
- Tables: `catalog_items`, `quotes`, `quote_lines`.

#### F8 Quote delivery, acceptance, deposit

Bucket 1. Folder `f8/`. Second money diagram.

- Ports: `CrmPort`, `DocPort`, `PaymentsPort`, `SmsPort`.
- Adapters: mock payments. Stripe later, same idempotency key, no card numbers stored.
- Steps: all scripted. Send link, chase, e-sign, deposit link, three failures to F22, then the job. Objection is a logged reason for a person.
- Tables: `quotes`, `payments`, `jobs`, `scheduled_work`, `consent_records`.

```mermaid
flowchart TD
  ready["Approved quote"] --> link["Script: send link, 14-day expiry, F19"]
  link --> chase["Worker: 48h, day 5, day 9"]
  chase --> accept{"customer accepts?"}
  accept -->|no| lost["Log objection. Person revises in F7 or closes lost."]
  accept -->|yes| sign["Script: e-sign and terms placeholder"]
  sign --> dep{"deposit required?"}
  dep -->|no| job["Create job, handoff F9"]
  dep -->|yes| pay["PaymentsPort link, same idempotency key"]
  pay -->|paid| job
  pay -->|three failures| human["F22"]
```

#### F9 Job dispatch

Bucket 1. Folder `f9/`.

- Ports: `CalendarPort`, `FieldPort`, `NotifyPort`, `SmsPort`.
- Adapters: mocks.
- Steps: materials check (a person orders parts), match, widen only on the ops path, emergency preempt, ETA, late-by-15-minutes reschedule through F5.
- Tables: `jobs`, `technicians`, `appointments`.

#### F10 Job completion and invoice

Bucket 1. Folder `f10/`.

- Ports: `AccountingPort`, `CatalogPort`, `FieldPort`, `PaymentsPort`.
- Adapters: mocks. Tax comes from tenant config applied in domain code.
- Steps: checklist, change-order lines the customer accepts, invoice with the deposit credited. No model. A prose extra waits until a person picks the SKU.
- Tables: `jobs`, `invoices`, `quote_lines`, `payments`.

#### F11 Payment and collections

Bucket 1. Folder `f11/`. Third money diagram.

- Ports: `AccountingPort`, `EmailPort`, `NotifyPort`, `PaymentsPort`, `SmsPort`, `TelephonyPort`.
- Adapters: mocks.
- Steps: record payment, card retries, day-3 and day-7 reminders, day-14 notice, dispute to F22, owner chooses collections or a write-off. No `call_ids`.
- Tables: `invoices`, `payments`, `scheduled_work`, `consent_records`, `escalation_tasks`.

```mermaid
flowchart TD
  due["Balance due from F10"] --> pay{"payment recorded?"}
  pay -->|yes| reviews["Handoff F12"]
  pay -->|declined| retry["Script: retry day 1, 3, 5, same idempotency key"]
  retry --> remind["Templates through F19: day 3, day 7, day 14"]
  remind --> dispute{"dispute?"}
  dispute -->|yes| human["F22"]
  dispute -->|no| owner["Manual: owner writes off or picks collections"]
```

#### F12 Review request and recovery

Bucket 1. Folder `f12/`.

- Ports: `CrmPort`, `EmailPort`, `NotifyPort`, `ReviewPort`, `SmsPort`.
- Adapters: mocks. The public link is a template the owner configured, sent only when the rating is 4 or 5.
- Steps: consent branch, private ask, one reminder, branch on the number, owner task under 4.
- Tables: `reviews`, `invoices`, `consent_records`.

#### F13 Upsell, maintenance, recall, win-back

Bucket 6. Folder `f13/`. The scan is a script. An open reply is the Sales Follow-up agent.

- Ports: `CrmPort`, `NotifyPort`, `PaymentsPort`, `SchedulerPort`, `SmsPort`.
- Adapters: mocks.
- Steps: eligibility, plan schedule from the catalog price, daily recall with a fresh F19 check, pause after three failures, win-back templates.
- Tables: `jobs`, `consent_records`, `scheduled_work`, `payments`.

#### F14 Referral loop

Bucket 1. Folder `f14/`.

- Ports: `CrmPort`, `PaymentsPort`, `SmsPort`.
- Adapters: mocks.
- Steps: program flag, ask, create the lead with the code through F1, credit only when the referred job is paid and the referrer is not the same contact.
- Tables: `referral_codes`, `leads`, `payments`, `contacts`.

#### F15 Marketing campaign loop

Bucket 1. Folder `f15/`. Phase 2. The owner supplies the offer text. No draft model.

- Ports: `NotifyPort`, `AnalyticsPort`. `AdsPort` and `SocialPort` are callable only from a scripted step after the owner approves, never from `ModelPort`.
- Adapters: mocks, later.
- Scripted: cap check, pause, weekly join of spend to leads. Launch is a staff action. `AdsPort` is not on a model.
- Tables: a new tenant-scoped campaign table in that PR. Until it exists, this module does not run.

#### F16 Finance back office

Bucket 1. Folder `f16/`. Phase 2.

- Ports: `AccountingPort`, `FieldPort`, `NotifyPort`, `PayrollPort`.
- Adapters: mocks. A person remains the submitter.
- Steps: match, variance over the configured percent to the owner, filing reminder. No `call_ids`. No pay and no file tools on a model.
- Tables: `invoices`, `payments`, `jobs`. Payroll and tax tables arrive in that PR, with forced RLS, or the module does not run.

#### F17 HR

Bucket 1. Folder `f17/`. Phase 2. No draft model.

- Ports: `DocPort`, `EmailPort`, `FieldPort`, `NotifyPort`. No model port.
- Adapters: mocks.
- Scripted: checklist, roster update after the human 30-day review. The post text is the person's. Background-check wording stays the placeholder.
- Tables: `technicians`, `users`.

#### F18 Tenant onboarding

Bucket 1. Folder `f18/`. Platform admin only.

- Ports: `TenancyPort`, `CatalogPort`, `KnowledgePort`, `TelephonyPort`, `NotifyPort`.
- Adapters: the same mocks the tenant will use, plus the isolation test that already has to pass for two tenants.
- Steps: create, RLS test, import, number, connection tests, owner sign-off, go-live flag. Two provisioning failures use `RetryBudget` and then a person.
- Tables: `tenants`, `users`, `phone_numbers`, `catalog_items`, `channel_keys`.

#### F19 Consent, quiet hours, recording

Bucket 1. Folder `f19/`. This is a gate the send ports call, not a campaign.

- Ports: `ConsentPort`, `SchedulerPort`, `SmsPort` and `TelephonyPort` only to cancel or to play a configured disclosure.
- Adapters: the consent adapter is the one the other modules already pass through. There is no second implementation.
- Steps: allow, defer to the next window, block, STOP cancels queued sends, deletion language hands off to F20. No `call_ids`.
- Tables: `consent_records`, `business_hours`, `scheduled_work`.

#### F20 Data deletion or export

Bucket 1. Folder `f20/`.

- Ports: `AuditPort`, `EmailPort`, `StoragePort`, `TenancyPort`, `TracePort`.
- Adapters: mocks. Storage is the port for blobs, because the host filesystem is ephemeral.
- Steps: log the clock, ack, verify identity, apply a hold, export link, delete and tombstone. A failed verification goes to F22. No `call_ids`. The step refuses to run from a chat tool result.
- Tables: `deletion_requests`, `audit_log`, and the tenant tables the script names in code.

#### F21 Owner digest

Bucket 1. Folder `f21/`.

- Ports: `AnalyticsPort`, `CrmPort`, `EmailPort`, `NotifyPort`.
- Adapters: mocks. `MetricsPort.snapshot` is the existing read.
- Steps: collect counts and exceptions, template the ten lines, urgent template to the owner and the backup, escalate if the ack is missing at 30 minutes. An owner reply of approve or decline on a task id resumes that task in the supervisor. A chatty reply does not change settings.
- Tables: aggregates over `leads`, `appointments`, `quotes`, `invoices`, `escalation_tasks`. The digest body is a `messages` row to the owner.

#### F22 Human escalation

Bucket 1. Folder `f22/`. Built with the harness, before F2 sends.

- Ports: `CrmPort`, `NotifyPort`, `TelephonyPort`.
- Adapters: mocks. The gateway places a transfer only when the API returns the rota target.
- Steps: set `handoff_state`, write the template summary, priority 1 on emergency, inbox task otherwise, SLA clock. No `call_ids`.
- Tables: `escalation_tasks`, `conversations`.

#### F23 Error, retry, dead-letter

Bucket 1. This module is `RetryBudget` plus the dead-letter row. The diagram stays documentation. ADR 0023 already says the executor does not run F23's graph.

- Ports: `NotifyPort`, `SchedulerPort`, `TracePort`. `KnowledgePort` and `StoragePort` are not called by the budget.
- Adapters: none beyond the observer.
- Steps: classify the typed error, retry, mark the adapter unhealthy on auth failure, ask once on validation, dead-letter, and open F22 when the subject is a booking, a payment, or an emergency.
- Tables: `outbox`, `workflow_runs`, `workflow_run_steps`, `escalation_tasks`.

### Options

**(a) A brain service, or a library in the API and the worker.**

The API already hosts the graphs, and it is the process staging runs. A library in that image, imported by the worker entry point, keeps tenant binding where ADR 0005 put it and keeps one deployable for the flows. A separate brain service would be a new Railway process, a new trust hop for `app.tenant_id`, and a bill, while staging does not run `apps/brain` today.

This is the wrong time to split if the motive is "agents should have their own service." [ADR 0012](0012-agent-runtime-port.md) already allows one container per agent behind `RuntimePort`, for a later AWS adapter. Standing those containers up for F1–F23 on Railway would multiply services inside a $100–$300 budget. The local compose file can keep that shape for experiments. Staging should not gain a service per flow.

It would be wrong the other way to run the 14-day collection ladder on the API's request threads. The worker is the second entry point for that, from ADR 0001. The library is shared. The process is not the request handler.

**(b) A durable workflow product, or Postgres jobs.**

`outbox`, `scheduled_work`, and `workflow_runs` are the queue. They commit with the state change, they survive a restart, and they are tenant-scoped. F2's 60 seconds, F6's reminders, F8's chases, and F11's ladder are rows with a `run_at`. An in-memory job dies when the process restarts, which Railway does.

Temporal, Inngest, a LangGraph Postgres checkpointer, or Redis would be a second product and a second bill. The checkpointer also fails ADR 0008 and ADR 0023: its tables are not this RLS. The worker today does not even deliver a port call. Teaching it to deliver through the harness comes before a new engine.

Revisit a workflow product when a flow needs compensation across vendors that these tables cannot name. F16's payroll, if it ever submits anywhere, is the candidate. F2 is not.

**(c) A chain, or a graph the model can loop.**

The canvas is a chain and rejects cycles. Counted repetition (three touches, three retries, the dunning days) is a new `scheduled_work` row, not an edge back to an earlier node. LangGraph stays the compiler for F1, which already uses it, and for the assistant. The harness does not compile twenty-three agent subgraphs to satisfy a reading of ADR 0004. That ADR's split still holds: audio at the edge, decisions in the API. Its subgraphs are allowed to be scripts.

A free graph is how a prompt skips F19 or types a price. The ux-roadmap pattern picker (ReAct, plan-execute, deep research) can wait until a flow's evals show the script failing. The default on that roadmap is already the simple rule step.

**(d) Per-tenant configuration, or per-workflow code.**

Code owns the step list, the port allow-list, and `call_ids`. Tenant data owns thresholds, hours, templates, catalog prices, and autonomy inside the set `NodePolicy` already allows. Entitlements stay with the platform admin (ADR 0024). A tenant's saved spec does not rewrite `F1_STEPS` (ADR 0025).

A tenant-edited tool list, or a tenant-edited prompt that adds a port, is the version of "per-tenant config" that breaks the registry. The spec may lower autonomy. It may not raise a step to `agent` or attach `PaymentsPort` to F2.

### Where this can be wrong

Arnold's rules are the ones to build. These are the places a strict reading can still be the wrong product, and the trade-off of following him anyway.

1. **F3 is a real agent.** Callers wander off a script, so the approval matches the job. The wrong build gives that loop `CalendarPort` or `PaymentsPort`. The build keeps those as handoffs to F5 and F8. The gateway stays a speaker and does not become a new Railway service. Voice minutes stay the expensive meter, and staging does not run the gateway today.
2. **F6 stays keywords.** "Yeah Tuesday is fine" becomes a clarification, not a booking. A classify call would catch more replies and would also turn mush into a yes, which the follow-up charter forbids. Open sentences go to the Sales Follow-up agent instead of a hidden classifier inside F6.
3. **F7 has no extract call.** Remote notes need a person to pick the SKU. That is slower than one extract, and it avoids pricing a real but wrong SKU. Arnold put this with invoicing, which stays free of a model.
4. **F13's agent is only the open reply.** The scan, the consent check, and the plan price stay a script. Folding those into the agent would let it invent a price. The trade-off is two mechanisms in one flow.
5. **F15 and F17 lost their draft calls.** Campaigns and job posts are only as good as the text a person typed. That is the cost of keeping model use to the approved list. A later approval can add one Ask draft without making either flow an agent.
6. **FAQ answers use pgvector.** An earlier pass of this ADR preferred `tsvector` until an eval failed. Arnold chose pgvector plus one call for knowledge answers. The risk is a retrieval leak across tenants or contacts. Chunks are stored with the session tenant, and the query uses that row-level setting. Embeddings in this build are a local deterministic function, so the path does not spend model money and does not call Gmail. GraphRAG remains the wrong tool: the entity links are already foreign keys.
7. **The desk `agent` radio.** It still says a step can act on its own. The harness allows that only for F3, the Personal Assistant, and an open F13 reply. Every other `agent` value fails the run.
8. **F2's send runs in the API process.** Staging has no worker. A separate worker or brain service would match ADR 0001's second entry point and would also be a new Railway service, which this work will not add. The harness writes the send through the mock port inside the API. The trade-off is a slow mock send on the API process. The mock returns immediately, so the webhook can still ack and the send stays out of the model path. Turning on the existing worker process later is a deploy decision for Arnold, not a new service definition.
9. **The harness stays in the API.** Moving it into the voice gateway for latency would put secrets next to audio. If a delegate is slow, shrink the tool list before moving the process.

### Rollout

Separate pull requests, highest money first. Each one branches from latest main. The harness runs in the existing API process. No new Railway service. Every SMS, email, and call is a mock. Gmail stays a mock.

| PR | What lands | Flows |
|---|---|---|
| 1 | Harness core, plus speed-to-lead as the hybrid | F2. F19, F22, and F23 ship here as the gate, the escalation, and the retry the hybrid calls. |
| 2 | Deterministic modules on the same run events | F1, F4, F5, F6, F7, F8, F9, F10, F11, F12, F14, F15, F16, F17, F18, F20, F21 |
| 3 | pgvector knowledge answer, one model call | The FAQ module. F3 and F13 call it later. No F-number is only an FAQ. |
| 4 | Sales Follow-up agent | F13. Clocks and eligibility use the scripted runner. The open reply uses the agent loop. |
| 5 | Personal Assistant on the same harness | No F-number. The desk agent. |
| 6 | Voice Receptionist | F3 |

F8 and F11 are the cash scripts, so they lead PR 2. F5 and F1 sit in that same PR because a deposit without a booking, and a booking without a lead, cannot be exercised. Splitting them further would stack more pull requests than the approval asked for.

### Coding rules this keeps

Object-oriented Python and TypeScript. One responsibility per class. Feature folders. Protocols in `packages/ports`, adapters outside the module. The API wires them. About two levels of nesting, with guard clauses. Tenant id from the session setting only. Isolation in Postgres, not in a prompt. One repository. The voice edge stays TypeScript and stays free of the database. Legal sentences stay the placeholder marker.

### Consequences

- Most of the journey never calls a model. The token bill stays near zero unless a key is set and a person opens an Ask draft, or F3 is actually taking calls.
- SMS, voice minutes, and payment-provider fees are the meters that can move the $100–$300 budget. Per-tenant caps for those are still the open question in the architecture. This record does not invent the numbers.
- ADR 0004's "every flow is a subgraph" is narrowed to "every flow is a module the supervisor can hand off to." It is not overturned on the voice split, the domain rules, or the ban on a model call in the F2 webhook.
- A saved spec with `autonomy: agent` fails closed.
- Staging gains no service from accepting this record. F2 does not send in staging until the worker process is running and delivering through ports.
- The architecture map stays as it is, apart from a row in the ADR index, until code lands and the execution path is real.
