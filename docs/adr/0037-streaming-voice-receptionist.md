# ADR 0037: Streaming voice receptionist inside the API

Date: 2026-12-21
Status: Accepted for this change

The phone receptionist can speak and listen at the same time. The audio stays in the existing FastAPI process. There is no extra Railway service and no new vendor key beyond `OPENAI_API_KEY`, which the Personal Assistant already uses.

## Decision

- `VoiceService.answer` returns SignalWire `<Connect><Stream>` only when `VOICE_STREAMING_ENABLED` is on and `OPENAI_API_KEY`, `PUBLIC_BASE_URL`, and `SIGNALWIRE_SIGNING_KEY` are set. Any miss, or any failure while building that TwiML, returns the existing `<Gather>` script. A call is not dropped because the stream could not be offered.
- The stream URL carries one `<Parameter name="token">`. The token is HMAC-SHA256 with `SIGNALWIRE_SIGNING_KEY` and binds `call_sid`, `tenant_id`, `from_number`, `to_number`, `after_hours`, and a two-minute expiry. The WebSocket reads the company only from that token. A start event whose call id does not match the token is closed with 1008.
- `VoiceStreamProvider` is the port. `OpenAIRealtimeVoiceProvider` is the default. Audio is 8 kHz G.711 μ-law (`audio/pcmu`) in both directions, which is the same encoding SignalWire sends, so the bridge does not resample. Turn-taking is server voice activity detection. The voice defaults to `shimmer` and can be set with `VOICE_REALTIME_VOICE`. When OpenAI emits `input_audio_buffer.speech_started`, the bridge sends SignalWire `clear` and cancels the model reply.
- The realtime session is given four function tools and no others: `check_slots`, `book_appointment`, `capture_lead`, `transfer_call`. They run under the token's company, through row-level security. `transfer_call` dials the number saved on the company, not a number the model supplies. An emergency still transfers after hours and notifies the office. The session does not import the Personal Assistant.
- When the model socket fails after the call is already connected, the bridge updates the live call with the scripted `<Gather>` when SignalWire credentials are present. On hangup, `call_logs` gets the duration. A call that saved nothing is marked `abandoned`.
- This supersedes the phone-path half of ADR 0004. The LangGraph brain is unchanged. The TypeScript voice gateway is not on this call.

## Consequences

- `PUBLIC_BASE_URL` must reach the API over WebSocket. The desk's HTTP proxy does not upgrade WebSockets.
- No migration. Outcomes stay inside the existing `call_logs` check.
- A second vendor (Deepgram, ElevenLabs) implements `VoiceStreamProvider` and does not change SignalWire or the CRM.
