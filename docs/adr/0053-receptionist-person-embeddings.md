# ADR 0053: In-memory sentence match for a caller who needs a person

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The owner decided to use both Luna's person label and phrase embeddings. The label landed first. This change adds the embedding match to the conversation-core turn.

## Decision

- Each example is one sentence tagged with a transfer reason, or a non-transfer example. There is no chunking and no keyword list.
- The embedding provider sits behind an interface. Example vectors are precomputed and held in memory. A turn does not query the database.
- The caller sentence match starts when the caller's turn ends, in parallel with Luna. The match records its own completion time.
- The match is used when the match itself finished within the 0.4 second limit, even if Luna took longer. The decision is made before speech is returned and before a tool runs.
- If the match is late or fails, the turn continues with the label and code rules and records an operator message.
- Either the label or the embedding can flag a needed person. The deterministic verifier makes the final decision.
- Examples are per company, with shared defaults. A bank refuses another tenant id.
- Live Gather calls stay unchanged.

## Consequences

- A slow embedding does not block the turn past the time limit.
- Waiting for a match that is still running can delay the first spoken words by up to the time limit.
- A match that finished in time is no longer dropped just because Luna's reply was slow.
- Live scores need `OPENAI_API_KEY`. Without that key, no live arm scores are reported.
