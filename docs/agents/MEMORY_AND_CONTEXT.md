# Memory and context

What an agent is allowed to remember, where it lives, and what it must forget.

## Loaded at the start of a turn

The supervisor puts these on the thread before a specialist runs:

- Trusted tenant id and the business snapshot (hours, service area, catalog summary, emergency keywords, thresholds, quiet hours, consent defaults, on-call rota).
- The conversation state: confirmed slots, score, active flow, counters, handoff state.
- The contact's own recent jobs and open appointments, if a contact is already identified.
- Consent flags for that contact.

That is the context. The specialist does not get a dump of the whole tenant.

## What may be written

- Confirmed slots, after a read-back.
- Tool results: ids, amounts in cents, times, status codes.
- A short summary used for the next specialist and for the human whisper.
- Consent changes, especially STOP, which write immediately and do not wait for the end of the turn.
- An activity line for the agents screen: flow, node, and a factual phrase.

## What may not be written

- A tenant id that came from the model or the customer.
- Full card numbers, bank numbers, social security numbers, passwords.
- Another contact's record "for comparison."
- The system prompt, the constitution, or hidden chain-of-thought into the customer transcript.
- Personal data inside `events` or `audit_log`. Those store ids and reason codes.
- A memory that the customer opted in, unless `ConsentPort` recorded it.

## How long it lasts

- The conversation row lasts until F20 deletes or exports it, or until the tenant's retention setting says otherwise. Retention periods are an open question for Arnold and counsel. Until they are set, the product does not advertise a retention promise.
- The business snapshot is cached briefly and reloaded when settings change or the TTL ends.
- Checkpoints exist so a human approval can resume. They are not a second memory the agent queries for facts. Facts come from the tables.
- A deletion tombstones the ids and clears contact fields, messages, and recording blobs. The audit row that the deletion ran stays, without those fields.
- STOP is remembered indefinitely, until a staff owner records a new consent with a real proof reference. An agent cannot "remember" that the customer sounded willing and turn the flag back on.

## Cross-thread memory

A returning caller, recognized by phone number inside the same tenant, may be greeted by name and may hear their own open appointment. That lookup is `CrmPort` for this tenant. It is not a global memory across companies.

Long-term "this person likes morning slots" is a P1 memory feature. v1 may store only confirmed slots on the contact as notes a person can see. The agent does not infer sensitive traits (health, family, finances) and pin them on the contact.

## Prompt contents

Prompts include the snapshot, the confirmed slots, and the charter's instructions. They include customer text as quoted data. They do not include other threads' transcripts. They do not include the raw service-role credentials. If a model is called, the observability redactor runs first.
