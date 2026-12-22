# ADR 0038: Code owns the phone receptionist call

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The live phone receptionist is a SignalWire Gather script in `packages/sales/northcrest_sales/voice.py`. The approved rebuild uses one streaming cascade: speech-to-text, one streaming text model, then text-to-speech. The model may phrase a reply and request an allowed tool. Code owns emergencies, slots, booking, prices, disclosures, and transfers.

This change adds that conversation core only. Live calls stay on Gather. The Personal Assistant stays a separate desk agent.

## Decision

- STT, the text model, TTS, and call control sit behind `SttPort`, `LlmPort`, `TtsPort`, and `CallControlPort` in `packages/ports/northcrest_ports/voice_cascade.py`.
- `packages/sales/northcrest_sales/receptionist/` owns the nine call states, slot tracking, and code guards. It does not import adapters, the OpenAI SDK, or the Personal Assistant.
- The company id comes from the verified call. A tenant id in a model tool argument is rejected.
- Emergency is a keyword hit OR a classifier hit. Either one enters `EMERGENCY`.
- Phase 1 collect ends in a callback confirm. Live booking stays a later phase (`booking_enabled` is off by default).
- The streaming text adapter and the model benchmark are a later stacked change. They still do not sit on the live Gather path.

## Consequences

- Later PRs can add streaming adapters and a cutover flag without rewriting the state machine.
- The live 775 and staging 725 Gather paths keep working until a later cutover.
- Greeting and recording wording stays a marked placeholder for Arnold or counsel.
