# ADR 0047: Receptionist tool contract and shared transfer control

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The receptionist conversation core already owns call states and guards. The owner's 2026-12-21 addendum names four model-facing tools and makes transfer a shared job: the model may call `transfer_to_human`, and code may force a transfer on its own. Either one is enough. Live Gather calls stay unchanged.

## Decision

- The model-facing tools are exactly `get_availability`, `book_appointment`, `transfer_to_human`, and `take_message`. Each state still exposes only the tools it allows.
- Calendar and transfer work sit behind ports with in-memory fakes. Booking stays disabled by default, so `get_availability` and `book_appointment` are not offered until a later calendar PR turns booking on.
- Code forces a transfer on the first request for a person, after two failed attempts to understand, after repeated tool failures, when the caller is upset, and on human-judgment topics: price quotes, complaints, billing, refunds, warranty, job status, and technical diagnosis. A configured published fee may still be spoken if the price guard allows it.
- Before a transfer the caller hears what will happen, and the human gets a short summary. If nobody answers, code takes a message and records an urgent callback.
- Emergencies still override every other path, by keyword or classifier. After the safety line, the call escalates to a person through the shared transfer.
- The model may offer at most two slots, and only slots the availability tool returned. A booking claim stays blocked until the tool confirms.
- A repeated sentence is dropped as soon as it completes, before it is handed on for speech. Collapsing only after the full stream would be too late if text-to-speech speaks sentences as they arrive.

## Consequences

- Later PRs can replace the fakes with a live calendar and a real transfer without changing the tool names.
- The live Gather path in `voice.py` is unchanged.
- Code cannot yet tell that an answer is missing from company knowledge, because this change has no knowledge lookup tool. The model is expected to call `transfer_to_human` in that case.
