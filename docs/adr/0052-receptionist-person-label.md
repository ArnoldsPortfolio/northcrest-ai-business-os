# ADR 0052: Same-call person-needed label

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

Code rules caught known transfer phrasings and missed unseen ones. The owner approved asking Luna whether a turn needs a person, and asked whether embeddings should be used.

## Decision

- The receptionist model adds one unspoken `LABEL` line on the same call, after the spoken reply. There is no extra model call.
- The label is stripped before speech. A missing or malformed label is ignored.
- The verifier may require a transfer from the existing rules, the model's `transfer_to_human` call, or a valid label. Code still chooses the destination, and the existing reason and summary checks still apply.
- This change does not put embeddings on the conversation path. The comparison harness may score embeddings offline. A later PR wires embedding matching into the turn.
- Live Gather calls stay unchanged.

## Consequences

- Putting the label last lets the first spoken sentence leave before the label arrives.
- The label adds a short instruction and a few output tokens to the same call.
- A live comparison needs `OPENAI_API_KEY`. Without that key, no live arm scores are reported.
