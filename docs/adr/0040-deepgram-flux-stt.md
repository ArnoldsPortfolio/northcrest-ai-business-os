# ADR 0040: Deepgram Flux speech-to-text for the phone receptionist

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The receptionist rebuild uses a streaming cascade. Speech-to-text sits behind `SttPort`. Live calls still use SignalWire Gather. This change adds only the Deepgram Flux adapter. ElevenLabs streaming and the audio cache stay later PRs.

## Decision

- `DeepgramFluxStt` in `packages/adapters/northcrest_adapters/deepgram_flux.py` implements `SttPort`.
- The socket is `wss://api.deepgram.com/v2/listen` with `model=flux-general-en`, `encoding=mulaw`, and `sample_rate=8000`.
- Every connection sends `mip_opt_out=true`. The query builder has no switch to omit it.
- `eager_eot_threshold=0.6` is set so Flux emits `EagerEndOfTurn` and `TurnResumed`. Without that parameter those events never fire. `0.6` is Deepgram's documented example: fewer false starts than `0.4`, still early enough for a later read-only lookup while the caller is speaking.
- Flux `TurnInfo` events map to domain events: `StartOfTurn` → `speech_started`, `Update` → `partial`, `EagerEndOfTurn` → `likely_end_of_turn`, `TurnResumed` → `turn_resumed`, `EndOfTurn` → `end_of_turn`. Deepgram types do not leave the adapter.
- Partial transcripts stay on the adapter. An end-of-turn event carries Flux `audio_window_end` as the end-of-turn timestamp. This PR does not start knowledge lookups.
- Connect timeout, read timeout, and a bounded reconnect raise `SttFailure`. A missing `DEEPGRAM_API_KEY` raises `DeepgramConfigError` only when the adapter is built. API startup does not construct it.
- The key and raw audio are not logged.

## Trade-offs

- Flux turn detection removes a separate voice-activity step, and it ties this stage to Deepgram.
- Eager end-of-turn can start later work sooner, and a `TurnResumed` event must cancel that work. That cancel path is later.
- `mip_opt_out=true` keeps call audio out of Deepgram's Model Improvement Program. Deepgram documents a pricing impact for that opt-out.
- The adapter is not on the live Gather path. `VOICE_STREAMING_ENABLED` stays off.

## Consequences

- A later call layer can turn `SttFailure` into the recorded fallback message.
- The opt-in live check is `DEEPGRAM_LIVE_CHECK=1 python3 scripts/deepgram_flux_live_check.py clip.wav`. CI does not run it.
