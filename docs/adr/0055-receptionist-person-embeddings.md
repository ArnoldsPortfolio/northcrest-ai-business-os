# ADR 0055: In-memory sentence match for a caller who needs a person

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
- A transfer flag needs the closest needs-a-person example to beat the closest ordinary example by a margin chosen on the development set. The development search embeds each development sentence once and reuses that vector. A call does not run that search.
- Ordinary examples cover a service-call fee, licensing, a callback, and a notice when the crew is nearby.
- When the label says none and only a weak match says yes, the match alone does not transfer. A strong match still may. Either method can still flag, and the deterministic verifier decides.
- Extra examples cover installation prices, diagnosis, complaints, and job status.
- Examples are per company, with shared defaults. A bank refuses another tenant id.
- The tested limits are stored constants: threshold 0.50, margin 0.04, and strong margin 0.30. They were tested on `text-embedding-3-small`. Retest if the model or the example phrases change. `PersonMatcher` uses those constants by default. The benchmark may still search and pass other limits.
- `build_live_person_matcher` embeds the example phrases once per process. It returns none, and logs, when there is no API key or the embedding fails, so the call continues on the label and the code rules. It is not connected to live calls.
- Live Gather calls stay unchanged.

## Consequences

- A slow embedding does not block the turn past the time limit.
- Waiting for a match that is still running can delay the first spoken words by up to the time limit.
- A match that finished in time is no longer dropped just because Luna's reply was slow.
- Live scores need `OPENAI_API_KEY`. Without that key, no live arm scores are reported.
