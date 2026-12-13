# ADR 0017: Microphone listen, auto-activate, and the voice phaser

Date: 2026-12-13
Status: Accepted for this build. Not merged and not deployed.

## Context

[ADR 0016](0016-assistant-elevenlabs-voice.md) speaks assistant replies. It does not listen. `SpeechToTextPort` is declared for a later server transcription of an audio clip and has no adapter. The owner asked for a desk control that starts and stops the microphone, a per-user setting to listen when the desk opens, and a visual that shows listening and speaking.

## Decision

- Voice in uses the browser Speech Recognition API behind `SpeechInput` (`features/assistant/listen/speech-input.ts`). A browser without that API reports that voice input is unavailable. The user can still type. The server port is not called, and no audio clip is stored.
- The microphone level comes from `AnalyserNode` on the `getUserMedia` stream (`AnalyserMicMeter`). The phaser draws that level. While a reply plays through the Web Audio engine, the same phaser switches to a speaking orb driven by an analyser on the playback graph. `prefers-reduced-motion` keeps the marks still and samples slowly.
- The listen control is a button with `aria-pressed`, the labels "Start listening" and "Stop listening", and Alt+L outside text fields.
- If the browser blocks the microphone until a gesture, the desk shows one button: "Allow microphone". It does not fail silently. If the browser has no microphone device, the desk says so. If speech recognition itself is missing, the desk says voice input is unavailable and typing still works.
- `assistant_listen_preferences` stores `auto_activate` for one staff user. The default is false. Inserts set `tenant_id` with `app_tenant()`. Row-level security is forced. Owner and dispatcher may read and save. Technician and platform admin receive 403. A `tenant_id` on the body is ignored.

## Consequences

- Auto-activate starts listening only when the desk opens and the saved value is true. Turning the setting on does not start the microphone until the next open, unless the user presses Listen.
- Recognition pauses while a reply is speaking, then resumes if the user is still listening.
- F1–F23 and the voice gateway are unchanged.

## Options considered

- Send the microphone audio to `SpeechToTextPort`. That port has no adapter, and the clip would have to be stored or forwarded. The browser recognizer already returns text, and the chat turn stays the existing message route.
