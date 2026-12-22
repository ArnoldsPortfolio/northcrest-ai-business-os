# ADR 0052: Same-call person-needed label

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

Code rules caught known transfer phrasings and missed unseen ones. The owner approved asking Luna whether a turn needs a person, and asked whether embeddings should be used.

## Decision

- The receptionist model adds one unspoken `LABEL` line on the same call, before the spoken reply. There is no extra model call. The line carries one reason from a fixed list. `none` means no person is needed. Code derives yes or no from that reason. The streaming port has no structured-output field, so the parser accepts commas or spaces and still checks the values strictly. Other fields may follow on the same line after the summary.
- The label comes first so code can read the decision before speech. The first spoken words wait for that short line. Putting the label last was faster to first words, but a dropped prefix leaked label text into speech.
- Label text is stripped even when the `LABEL` prefix is missing, the line is malformed, or the marker is split across stream chunks.
- A missing or malformed label is logged and counted. The benchmark reports the valid-label rate and the spoken-label count.
- Ordinary turns stay ordinary: a request for a technician to come out, a booking change, a visit or service-call fee, payment methods, financing, licensing, insurance, a callback, or a note. A quote is the price of a specific repair or installation. Asking why something is happening or what is wrong is diagnosis. Describing a problem while asking for a visit is not.
- Code checks a needed-person label against those known facts before it transfers. An explicit request for a person always transfers.
- A declined topic does not force a transfer. A missing outcome, such as never receiving a refund, still transfers. A later affirmed request after `but` still transfers. An affirmed emergency phrase still enters emergency. A negated emergency phrase does not hide a later refund request.
- The verifier may require a transfer from the existing rules, the model's `transfer_to_human` call, or a valid label. Code still chooses the destination, and the existing reason and summary checks still apply.
- This change does not put embeddings on the conversation path. The comparison harness may score embeddings offline. A later PR wires embedding matching into the turn.
- Live Gather calls stay unchanged.

## Consequences

- First spoken words wait for the leading label line. That is slower than speaking immediately, and it is the accuracy choice.
- The label adds a short instruction and a few output tokens to the same call.
- A live comparison needs `OPENAI_API_KEY`. Without that key, no live arm scores are reported.
