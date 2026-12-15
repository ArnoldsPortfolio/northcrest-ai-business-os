# ADR 0027: Expand the Personal Assistant without letting it act alone

Date: 2026-12-15
Status: Proposed. Waiting for Arnold's approval. This record does not change product code, does not deploy, and must not be merged until Arnold says so.

The capability-by-capability spec is [docs/personal-assistant-expansion.md](../personal-assistant-expansion.md).

## Context

The Personal Assistant Agent is the owner's desk chat ([ADR 0015](0015-personal-assistant-agent.md)). A dispatcher may chat and read. A technician and a platform admin may not. It is not F1–F23.

Two turns exist today:

- The desk chat in `packages/assistant` reads a fleet snapshot and may call read-only tools. Approve, reject, and memory editing are not on the screen. `assistant_memories` and `assistant_suggestions` exist. The learning loop is not wired.
- Pull request 31 added a second, read-only turn on the shared harness (`fleet_counts` only). Pull request 33 exposes it at `POST /v1/harness/runs` with `flow` set to `personal_assistant`. The desk chat route still uses the older graph.

[ADR 0026](0026-agent-harness-placement.md) allows a tool-using agent for three roles only: the Voice Receptionist (F3), this assistant, and Sales Follow-up (an open reply on F13). Everything else is a script, one wording call, or one FAQ retrieval. Staging runs the desk and the API. The harness stays in the API process. SMS, email, and calls are mocks. Gmail is a mock. There is no SignalWire adapter, no Resend adapter, and no MCP server in the product.

Appointments already refuse an overlap for the same technician (`appointments_no_overlap`). Team meetings are a separate table and are not in that constraint.

Arnold asked the assistant to watch the other agents, propose actions, learn habits, notify him, read team mail, catch bad schedules, and gain MCP tools. The default he set for this expansion: suggestions only. Nothing is sent or booked without a human click.

## Decision

Keep the expansion inside `packages/assistant`, hosted by the API process. No new Railway service. No new environment variable, auth change, billing change, or Neon change in the pull request that accepts this record. A later code pull request may add a table only after Arnold approves that slice.

Classify each capability before any model is called:

| Capability | Kind | Acts on its own? |
|---|---|---|
| Watch F3, F13, and workflow runs | Script over rows the API already writes | No |
| Propose a course of action | Script files a suggestion. One wording call only for the daily digest, and only in Ask | No. A click is required |
| Learn habits | Script writes structured preference rows | No. A habit never sends or books |
| Notify the owner | Script, in the desk first | No outbound message in the first slices |
| Read team mail and suggest a calendar event | Off until a mailbox is connected. Then one retrieval plus one draft | The event is a suggestion. It is not created on the calendar |
| Catch travel gaps, overload, and a meeting on top of a job | Script over appointments and team meetings | No. It does not move the job |
| MCP | Read-only server on the API, after the reads exist | Write tools stay suggestions |

The assistant agent loop is reserved for a turn where the owner is already in the chat and asks a question. Monitoring, matching a double-book, and filing a suggestion do not enter that loop. That keeps the approved rule: an agent is used only where a script cannot do the job.

### How it watches

Do not add a message bus or Redis. [ADR 0007](0007-postgres-outbox-no-redis.md) already stores side effects as rows. When a harness run finishes, the same API request writes at most one suggestion if the run is `escalated`, `dead_letter`, or `blocked`, or if the output names an open balance. That is a write beside the run, not a poll and not a new service.

A poll of those tables is the later path for rows written when the owner is offline. It belongs on the existing worker entry point, which staging does not run. Until Arnold starts that process, the assistant only sees runs the API itself just finished. Email, once connected, is the one place a poll is justified, and it stays off in the first slices.

### What it is allowed to do

Suggest. The owner or dispatcher clicks. The click is the only path to a later send or booking, and that later path still goes through F19 and the verifier. The assistant does not gain `SmsPort`, `EmailPort` toward a customer, `PaymentsPort`, or `CalendarPort.hold`.

Habits live in `assistant_memories` as rows the owner can list and delete. They are not embeddings. The FAQ pgvector table (`knowledge_chunks`) is for tenant knowledge articles. It is not a store of the owner's behavior.

### Notifications

The first channel is the desk the owner already opens: the suggestion list from ADR 0015. No web push, no SignalWire SMS, and no Resend mail in the first slices. Those vendors are not in the repository. Telephony is shaped for Twilio or Telnyx ([ADR 0003](0003-ports-and-mock-telephony.md)). Naming SignalWire would be a third telephony vendor. Naming Resend would be a new email vendor beside the mock `EmailPort`.

Quiet hours and a per-tenant cap apply before any later channel. Urgent means an F22 emergency or a technician with two committed visits and no drive gap. Everything else waits for a digest.

### Mail

Reading a staff mailbox is off. Gmail stays the mock. A real Gmail or Outlook connection needs an OAuth app Arnold verifies with that vendor. This record does not start that app. Customer SMS and email stay on the consent gate. They are not "team messages."

### MCP

Recommend **option B first**: the API exposes a read-only MCP surface for this tenant's fleet counts, open suggestions, and today's appointments. The owner can point Claude or ChatGPT at it later. Writes are not tools. They are the same suggestions the desk already shows.

Option A (the assistant calls outside MCP servers for calendar, mail, QuickBooks, or Jobber) waits until Arnold names the product and accepts its OAuth cost. Option C (both) is the end state only after B is read-only and A has one named server. Building both now couples the assistant to vendors we do not run.

"Most used tools" is **not** a measured ranking. The repository has no usage analytics for outside products. The assumption, taken from the workflow map rather than from logs, is that a home-services owner lives in the dispatch day, the unpaid invoices, and the escalations. QuickBooks and Jobber are examples Arnold named. They are not a finding from this codebase.

## Phased build

Smallest money-relevant slice first. Each slice is its own later pull request. None of them deploy, add a service, or send for real.

1. **Open money and failed runs.** When the API finishes a harness run that escalated, dead-lettered, or left a balance, write one `assistant_suggestions` row. No model. In-app only. This is the slice that surfaces an uncollected invoice and a failed speed-to-lead.
2. **Schedule guard.** A script compares appointments and team meetings for a missing drive gap, too many jobs in a day, and a meeting that sits on a job. The overlap constraint already blocks two appointments. This slice covers what that constraint does not. Suggest only.
3. **One digest line.** At most one wording call per tenant per day, in Ask, over the suggestions from slices 1 and 2. No key means a template. A cap drops the rest until tomorrow.
4. **Habits the owner can see.** After approve and reject exist, store a preference row with its evidence. The desk lists it and deletes it. A habit does not change autonomy.
5. **A channel beyond the desk.** Only after Arnold picks in-app-only, email, or SMS. Still mocked until he names a vendor and puts a key in the host himself.
6. **A mailbox.** Only after the consent rules in the spec are accepted. Calendar events from that mail are suggestions.
7. **Read-only MCP (option B).** Fleet, suggestions, and today's board. No write tools.

## Decisions Arnold has to make

1. **Channel.** Stay in the desk for the first slices, or also ping by email or SMS, and with which vendor. The recommendation is the desk first.
2. **Mail.** Whether the assistant may read any staff mailbox, whose, and which folders. The recommendation is off until he says otherwise.
3. **MCP.** B first (recommended), A for a product he names, or both. The recommendation is B, read-only, after the suggestion list exists.

## Consequences

- F3 and F13 are not wrapped in a second agent. The assistant reads their run rows.
- A suggestion is not a send. Customer-facing legal text stays the placeholder.
- Token use stays at zero until slice 3, and then one short call per tenant per day when a key is set.
- Accepting this record does not merge it and does not change staging by itself.
