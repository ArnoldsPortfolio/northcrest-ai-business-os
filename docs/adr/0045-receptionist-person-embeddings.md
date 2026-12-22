# ADR 0045: In-memory sentence match for a caller who needs a person

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The owner decided to use both Luna's person label and phrase embeddings. The label landed first. This change adds the embedding match to the conversation-core turn.

## Decision

- Each example is one sentence tagged with a transfer reason, or a non-transfer example. There is no chunking and no keyword list.
- The embedding provider sits behind an interface. Example vectors are precomputed and held in memory. A turn does not query the database.
- The caller sentence is embedded concurrently with Luna, with a strict time limit. Timeout or error continues with the label and code rules and records an operator message.
- If Luna has already produced a spoken sentence before the match finishes, the late match is ignored for that turn.
- Either the label or the embedding can flag a needed person. The deterministic verifier makes the final decision.
- Examples are per company, with shared defaults. A bank refuses another tenant id.
- Live Gather calls stay unchanged.

## Consequences

- A slow embedding does not block the turn past the time limit.
- Ignoring a late match can miss a transfer that the embedding would have caught.
- Live scores need `OPENAI_API_KEY`. Without that key, no live arm scores are reported.
