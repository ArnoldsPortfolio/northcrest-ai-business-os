# ADR 0016: ElevenLabs voice for the Personal Assistant Agent

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

[ADR 0015](0015-personal-assistant-agent.md) left spoken replies on the browser's speech synthesis and left the voice ports unimplemented. The desk proxy also read every body as text, which would corrupt an audio response. The owner asked for one high-quality ElevenLabs voice now, with the catalog shaped so more voices can be chosen in the desk later.

## Decision

- `VoiceSynthesizer` is the port. `ElevenLabsSynthesizer` calls `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream` with `optimize_streaming_latency=0` and `output_format=mp3_44100_128`. The model is `ELEVENLABS_MODEL_ID`, default `eleven_multilingual_v2`. The route returns one `audio/mpeg` body so the desk can fade the whole clip.
- `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` come from the API host environment. The default voice id is `VrUPKj92idNr4XrmO032` (Hailey). An empty key builds `UnavailableSynthesizer`. `GET /v1/assistant/voice` returns `available: false` and `fallback: browser`. `POST /v1/assistant/voice` returns 503 `Voice unavailable`. The desk then uses the browser's speech synthesis. The key is not in either response.
- `VoiceCatalog` holds the voices the route will speak. This build registers one entry. The POST body may include `voice_id`. A missing id uses the catalog default. Any other id is rejected. There is no voice picker in the desk yet.
- `VoiceBudget` caps characters per request (`ELEVENLABS_MAX_CHARACTERS`, default 2000) and requests per tenant per minute (`ELEVENLABS_RATE_LIMIT`, default 20). The tenant id is the session tenant from `reject_body_tenant`. A `tenant_id` on the body is ignored. The window is process-local. There is still no Redis.
- Owner and dispatcher may call the route. Technician and platform admin receive 403. Audio is not stored. Recording stays off.
- The desk proxy forwards request and response bodies as bytes (`apps/admin-web/features/desk-proxy/forward.ts`).
- The player ramps gain up at the start of a clip and down at the end, and again when playback stops. Sending a new message stops the clip that is playing.

## Consequences

- A missing or failing vendor call does not block the chat. The reply text stays on screen, and the browser speaks it when ElevenLabs is unavailable.
- The API key stays on the API process. The browser only receives audio bytes or a status document.
- Push-to-talk capture is [ADR 0017](0017-assistant-listen.md). Memory and the suggestion worker remain later work. This ADR does not change F1–F23 or the voice gateway.

## Options considered

- Call ElevenLabs from the desk. The key would ship to the browser.
- Use the non-streaming text-to-speech endpoint. The stream endpoint is the one this voice calls. The desk still receives one clip so the gain ramp can cover the whole reply.
