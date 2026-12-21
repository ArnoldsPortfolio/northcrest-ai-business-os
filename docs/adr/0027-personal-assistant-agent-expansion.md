# ADR 0027: Expand the Personal Assistant without letting it act alone

Date: 2026-12-15
Status: Arnold approved these decisions on 2026-12-15 and will merge the record himself. This pull request does not change product code and does not deploy.

The capability-by-capability spec is [docs/personal-assistant-expansion.md](../personal-assistant-expansion.md).

## Context

The Personal Assistant Agent is the owner's desk chat ([ADR 0015](0015-personal-assistant-agent.md)). A dispatcher may chat and read. A technician and a platform admin may not. It is not F1–F23.

Two turns exist today:

- The desk chat in `packages/assistant` reads a fleet snapshot and may call read-only tools. Approve, reject, and memory editing are not on the screen. `assistant_memories` and `assistant_suggestions` exist. The learning loop is not wired.
- Pull request 31 added a second, read-only turn on the shared harness (`fleet_counts` only). Pull request 33 exposes it at `POST /v1/harness/runs` with `flow` set to `personal_assistant`. The desk chat route still uses the older graph.

[ADR 0026](0026-agent-harness-placement.md) allows a tool-using agent for three roles only: the Voice Receptionist (F3), this assistant, and Sales Follow-up (an open reply on F13). Everything else is a script, one wording call, or one FAQ retrieval. Staging runs the desk and the API. The harness stays in the API process. SMS, email, and calls are mocks. Gmail is a mock. There is no SignalWire adapter, no Resend adapter, and no MCP server in the product.

Appointments already refuse an overlap for the same technician (`appointments_no_overlap`). Team meetings are a separate table and are not in that constraint.

Arnold asked the assistant to watch the other agents, propose actions, learn habits, notify him, read team mail, catch bad schedules, and gain MCP tools. The default he set for this expansion: suggestions only. Nothing is sent or booked without a human click.

## Arnold decided on 2026-12-15

He approved the record. He will merge it himself. The build follows this list. Each item has the risk that should stay visible.

1. **Embeddings.** `EmbeddingPort` defaults to OpenAI `text-embedding-3-small` at 1536 dimensions. A migration changes the vector column. A re-index command fills it again. With no `OPENAI_API_KEY`, the hash embedder stays and must emit 1536 dimensions so it fits the column.
   - **May be wrong / trade-offs.** A hash stretched to 1536 retrieves worse than the model, and a re-index rewrites every chunk. If production has no key, search quality drops unless the status says the embedder is the mock.

2. **Voice.** ElevenLabs does text-to-speech and speech-to-text behind ports, for F3 and the owner's voice chat. The gateway is coded and not deployed.
   - **May be wrong / trade-offs.** One vendor covers both speakers. Undeployed gateway code does not change the live mock.

3. **F6 reminders.** A model classifies free text and fills slots. The customer hears an approved template. Low confidence escalates to staff. A free-form reply is a per-tenant flag, default off. Consent and STOP stay in code.
   - **May be wrong / trade-offs.** The classifier can hear "yes" in a hesitant sentence. The free-form flag can promise a time the calendar does not hold.

4. **F7 quotes.** Deferred. This work does not change quoting.
   - **May be wrong / trade-offs.** Remote notes still need a person to pick the SKU. That avoids a wrong catalog line and does not speed the quote.

5. **F3 may book.** The receptionist may search skill, availability, and drive gaps, and may book on the existing path. `appointments_no_overlap` still rejects the second hold.
   - **May be wrong / trade-offs.** The constraint stops two winners. It does not stop a confident wrong window. Drive-gap minutes are still an assumption.

6. **Web research.** `WebSearchPort` calls a search API, not a browser VM: a VM costs more, waits longer, and lets page scripts into the prompt. Fetched text is untrusted, stripped of instructions, and given no tool and no write.
   - **May be wrong / trade-offs.** Stripping known phrases misses new ones. Pages that only render in JavaScript are invisible.

7. **Schedule guard.** Flag a missing drive gap, too many jobs, and a meeting on a job. The assistant proposes a fix in desk chat and in voice chat. A click applies it.
   - **May be wrong / trade-offs.** The click can move a visit the owner skimmed. The gap default is still an assumption, not measured drive time.

8. **Habits.** Learning is silent. Owners and dispatchers cannot read the rows. Only the platform admin can. The privacy terms must disclose the learning. A deletion request must erase the rows. Delete stays on the admin side.
   - **May be wrong / trade-offs.** Hidden rows are hard for the owner to challenge. The disclosure is still a placeholder. If it is not on the terms people actually see, learning should not run. Admin-only delete means an erasure request waits on the platform admin.

9. **Owner voice metering.** Each paid tier has a monthly voice-minute cap. At the cap, the owner gets a graceful message. The approved numbers now live in the plan catalog: `tier_1` 100, `tier_2` 400, `tier_3` 1,000. Phone calls bill carrier duration, and a desk voice turn bills at least one minute.
   - **May be wrong / trade-offs.** A desk turn that lasts a few seconds still bills one minute. Minutes are counted only on the path that hits the API.

10. **Alerts.** The desk only, for now. No SMS, no email ping, no web push.
    - **May be wrong / trade-offs.** An owner who is not in the desk misses the alert. That is accepted until a later channel is chosen. A ping per run would train them to ignore emergencies, so the desk still caps and digests.

11. **Team mail.** Yes, with each person's explicit consent. `MailboxPort` stores a per-user opt-in and a revocation. The real provider is Outlook or Gmail. The adapter stays a mock until OAuth is set up. Google's restricted-scope security assessment costs time and money. That assessment is not started here.
    - **May be wrong / trade-offs.** Consent per person still fails if the folder is wider than they meant. Gmail's restricted-scope review can block a real connection for a long time and can cost a fee this repo does not record. The mock must not be described as live Gmail. Customer mail stays on F19 and is not this port.

12. **MCP is option A.** The assistant consumes outside MCP servers through `McpClientPort`. Reads come first. Writes stay suggestions until a click. The named servers are QuickBooks, Jobber, Google Calendar, Notion, Stripe, and Slack. Each tenant connects its own account. Tokens are encrypted. Mocks stand in until keys exist.
    - **May be wrong / trade-offs.** A read-shaped tool can still hide a write. Stripe, QuickBooks money moves, and Slack posts are the ones that must stay clicks. Option B is not chosen, so Claude and ChatGPT cannot call the fleet through us. Encrypted tokens are useless if the encryption key is missing, and this record does not put that key in git or in Railway.

## Decision

Keep the expansion inside `packages/assistant`, hosted by the API process. No new Railway service. No new environment variable, auth change, billing change, or Neon change in the pull request that accepts this record. A later code pull request may add a table only after Arnold approves that slice.

Classify each capability before any model is called:

| Capability | Kind | Acts on its own? |
|---|---|---|
| Watch F3, F13, and workflow runs | Script over rows the API already writes | No |
| Propose a course of action | Script files a suggestion. One wording call only for the daily digest, and only in Ask | No. A click is required |
| Learn habits | Script writes structured preference rows the platform admin can read | No. A habit never sends or books. Owners and dispatchers cannot open the rows |
| Notify the owner | Script, desk only | No SMS, email ping, or web push |
| Read team mail and suggest a calendar event | `MailboxPort`, one retrieval plus one draft, after that person's opt-in | The event is a suggestion. The provider stays a mock until OAuth |
| Catch travel gaps, overload, and a meeting on top of a job | Script. The assistant proposes a fix in chat and voice | A click applies the fix. The script does not move a job by itself |
| MCP | `McpClientPort` consumes outside servers. The tool list is config | Reads first. A write stays a suggestion |

The assistant agent loop is reserved for a turn where the owner is already in the chat and asks a question. Monitoring, matching a double-book, and filing a suggestion do not enter that loop. That keeps the approved rule: an agent is used only where a script cannot do the job.

### How it watches

Do not add a message bus or Redis. [ADR 0007](0007-postgres-outbox-no-redis.md) already stores side effects as rows. When a harness run finishes, the same API request writes at most one suggestion if the run is `escalated`, `dead_letter`, or `blocked`, or if the output names an open balance. That is a write beside the run, not a poll and not a new service.

A poll of those tables is the later path for rows written when the owner is offline. It belongs on the existing worker entry point, which staging does not run. Until Arnold starts that process, the assistant only sees runs the API itself just finished. A mailbox poll is allowed only for a user who has opted in, and only against the mock until OAuth exists.

### What it is allowed to do

Suggest. The owner or dispatcher clicks. The click is the only path to a later send or booking, and that later path still goes through F19 and the verifier. The assistant does not gain `SmsPort`, `EmailPort` toward a customer, `PaymentsPort`, or `CalendarPort.hold`.

Habits live in `assistant_memories`. They are not embeddings. Owners and dispatchers do not list them. The platform admin does. A deletion request erases them from the admin side. The FAQ pgvector table (`knowledge_chunks`) is for tenant knowledge articles. It is not a store of the owner's behavior. Embeddings for that table move to `EmbeddingPort` at 1536 dimensions, with the hash fallback when no key is set.

### Notifications

Alerts go to the desk only. No web push, no SignalWire SMS, and no Resend mail. Those vendors are not in the repository. Quiet hours and a per-tenant cap still apply inside the desk. Urgent means an F22 emergency or a schedule clash. Everything else waits for a digest on the desk.

### Mail

Team mail is in scope, one person at a time. `MailboxPort` reads only after that person opts in, and revocation turns the read off. The live providers are Outlook and Gmail. Until OAuth exists, the adapter is a mock. Google's restricted-scope security assessment costs time and money, and it is not started in this record. Customer SMS and email stay on the consent gate. They are not this port.

### MCP

Arnold chose **option A**. `McpClientPort` calls outside MCP servers. Reads run. A write becomes a suggestion until a click. He later named the servers: QuickBooks, Jobber, Google Calendar, Notion, Stripe, and Slack. Each tenant connects its own account. Tokens are stored encrypted. No real credential is in git. The adapters stay mocks until keys exist. Stripe charges, QuickBooks money moves, and Slack posts are writes and stay suggestions. Option B, this product exposing an MCP server, is not the decision. Option C is not the decision.

There is still no usage ranking that measured these six. Arnold named them. The client ships that list and does not add others on its own.

## Phased build

Smallest money-relevant slice first. Each slice is its own later pull request. None of them deploy, add a service, or send for real.

1. **Open money and failed runs.** When the API finishes a harness run that escalated, dead-lettered, or left a balance, write one `assistant_suggestions` row. No model. In-app only. This is the slice that surfaces an uncollected invoice and a failed speed-to-lead.
2. **Schedule guard.** A script compares appointments and team meetings for a missing drive gap, too many jobs in a day, and a meeting that sits on a job. The overlap constraint already blocks two appointments. This slice covers what that constraint does not. Suggest only.
3. **One digest line.** At most one wording call per tenant per day, in Ask, over the suggestions from slices 1 and 2. No key means a template. A cap drops the rest until tomorrow.
4. **Silent habits.** Store a preference row after repeated accepts. Only the platform admin can list or delete it. A deletion request erases it. The privacy-term disclosure stays a placeholder until counsel replaces it.
5. **Desk alerts only.** No second channel in this build.
6. **Mailbox mock.** Per-user opt-in and revocation. Calendar events from that mail are suggestions. Live Gmail or Outlook waits on OAuth, including Google's restricted-scope assessment.
7. **MCP client.** `McpClientPort` for QuickBooks, Jobber, Google Calendar, Notion, Stripe, and Slack. Reads first. Money moves and Slack posts stay suggestions. Tokens are encrypted. Adapters stay mocks until keys exist.

## Decisions Arnold has to make

The channel, the mailbox consent rule, and the MCP direction are decided above. Still open, and not a reason to block the record:

- Which outside MCP servers to put on the configurable list, when he is ready to name them.
- The counsel text that discloses silent habit learning. Until that text exists, the learning slice should not run against real staff.

The per-tier voice-minute numbers were locked after this record: `tier_1` 100, `tier_2` 400, and `tier_3` 1,000, in the plan catalog.

## Consequences

- F3 and F13 are not wrapped in a second agent. The assistant reads their run rows.
- A suggestion is not a send. Customer-facing legal text stays the placeholder.
- Token use stays at zero until slice 3, and then one short call per tenant per day when a key is set.
- Accepting this record does not merge it and does not change staging by itself.
