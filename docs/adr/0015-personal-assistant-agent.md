# ADR 0015: Personal Assistant Agent

Date: 2026-12-12
Status: Accepted for this build. Not merged and not deployed.

## Context

Arnold asked for a main assistant inside the desk: chat, voice later, memory of the owner's preferences, and a next step after every update. The journey agents F1–F23 stay the customer path. This assistant is for the business owner.

Arnold approved these defaults on 2026-12-12:

- Voice input is push-to-talk, and that capture is still later. Spoken replies started on the browser's speech synthesis. [ADR 0016](0016-assistant-elevenlabs-voice.md) adds ElevenLabs for those replies, with the browser as the fallback when no key is set. Realtime voice-to-voice waits.
- The text model is `gpt-6-luna`, chosen with `ASSISTANT_MODEL`. An empty `OPENAI_API_KEY` means mock mode.
- The owner decides and, later, manages memory. A dispatcher may chat and read. A technician has no access. A platform admin has no access to a tenant's assistant.

## Decision

The product name is **Personal Assistant Agent**. It is a new feature package, `packages/assistant`. It is not a change to F1–F23. It imports ports. The API process is the only composition root and the only code that constructs `OpenAIModelAdapter`.

Phase 1, this change:

- `ModelPort` with `MockModelAdapter` and `OpenAIModelAdapter` (Responses API, `store=false`). `build_model_binding()` in `apps/api/northcrest_api/assistant_wiring.py` selects the mock when `OPENAI_API_KEY` is empty or whitespace, and otherwise uses `ASSISTANT_MODEL` (default `gpt-6-luna`) and `ASSISTANT_REASONING_EFFORT` (default `low`).
- Alembic `0003_main_assistant` adds `assistant_threads`, `assistant_messages` (monthly partitions), `assistant_memories`, and `assistant_suggestions`. Each has `tenant_id`, forced row-level security on `tenant_id = app_tenant()`, and grants to `northcrest_app` and `northcrest_worker`. Inserts call `app_tenant()`.
- Chat routes under `/v1/assistant`. The tenant id comes from the session. A `tenant_id` on the body is ignored. Technician and platform admin receive 403.
- Each turn loads a fleet snapshot through `FleetReadPort` (counts, quotes, invoices, escalations, leads, appointments, metrics, activity). The snapshot omits customer names, phones, and emails. Prompts are redacted again at the OpenAI boundary.
- Model tools are read-only. `LoopGuard` stops the turn after 6 tool calls. The mock adapter does not call tools and does not open a network connection. Its reply quotes the fleet counts and the largest waiting quote.
- `ChatNextSteps` stores up to three proposed suggestions for the open quote, unpaid invoice, and escalation on that turn. Dollar amounts come from the rows. `score` is a capped rank because the column is `numeric(6, 3)`; the dollar amount is `money_impact_amount`. A second turn with the same subject does not insert a duplicate. If nothing is open, the response includes one unsaved "Nothing needs you right now" step.
- The desk adds `features/assistant`: a side panel on every page an owner or dispatcher can use, a launcher with the open-suggestion count, and `/assistant`. The panel and the page show the reply and the next steps. Approve, reject, and memory editing are not on the screen yet.

These choices fill gaps in the spec, which assigned the full suggestion engine, memory, voice, and this ADR to later phases:

- Threads and messages use `ThreadStorePort`. The spec's port list did not name one, and the service cannot import the Postgres adapter.
- A dispatcher lists their own threads, not the owner's.
- `assistant_messages.thread_id` references `assistant_threads`. Suggestion `thread_id` stays a plain uuid so a later event can file a suggestion with no thread.
- "Unpaid" in phase 1 means `balance_amount > 0` and status is not `paid`. The seeded invoice is not past its due date.
- `GET /v1/assistant/suggestions` is a read so the desk can show next steps after a reload. Decide and refresh routes are not implemented.
- `VoiceSynthesizer` and the binary desk proxy are [ADR 0016](0016-assistant-elevenlabs-voice.md). `TextToSpeechPort` stays declared for later push-to-talk capture.
- This ADR, the architecture update, and `MERMAID.md` land with the code because the repository rule requires them in the same change. The spec had listed that doc pass as phase 5.

Later phases, not in this change: the event worker on `assistant.suggest`, approve/reject and human gates, quiet-hour holds, memory learning, push-to-talk capture, the monthly budget cap, and the scripted eval set. Spoken playback is [ADR 0016](0016-assistant-elevenlabs-voice.md).

## Consequences

- F1–F23 do not import the OpenAI SDK. Speed-to-lead still does not call a model.
- `OPENAI_API_KEY` stays in the host environment. The status route returns the mode and the model name. It does not return the key.
- Recording stays off. This phase stores no audio.
- No merge and no deploy until Arnold says so.

## Options considered

- Fold the assistant into the journey supervisor. That would mix an owner conversation with the customer flows and their human interrupts.
- Call OpenAI from the desk. The key would ship to the browser, and the fleet numbers would not be forced through the tenant-scoped repositories.
