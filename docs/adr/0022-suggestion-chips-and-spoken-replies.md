# ADR 0022: Suggestion chips, delete confirmation, and spoken replies on the Agents tab

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

The Agents tab lists next steps as cards, and delete was a small text control whose request never left the browser: the desk proxy had no DELETE handler. Spoken replies also stopped after the chat moved onto this tab. Staging still has `ELEVENLABS_API_KEY` set. A chat turn on 2026-12-13 did not call `GET` or `POST /v1/assistant/voice`. The hidden assistant runtime could keep speech recognition running on `/agents`, and the audio context was created only after the reply request returned.

## Decision

- A suggestion chip uses the `prompt` field from the assistant graph. Clicking it sends that text as the next owner message. `show_clear` has an empty prompt and is not a chip. The desk does not parse the reply body for options.
- Delete is a trash control on each history row and in the open chat header. Both ask in a dialog, then soft-delete the thread and its messages under the session tenant.
- The desk proxy forwards DELETE. The send click primes the Web Audio context before the await. The reply is spoken as soon as it arrives. On `/agents` and `/assistant`, the page's own listen session owns the microphone, and recognition pauses while a reply plays.

## Consequences

- Hailey still comes from `ELEVENLABS_VOICE_ID` (default `VrUPKj92idNr4XrmO032`) when the key is set. An empty key still falls back to the browser voice.
- Suggestion decisions that change money or bookings are still a later phase. A chip only sends a message.
