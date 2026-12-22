# Plan: move the phone receptionist from the Gather script to the new conversation core

Status: plan only. Nothing here changes live calls.

## Why
The live line is a fixed script (problem, name, address or ZIP, read-back). It cannot follow a caller who goes off the script. The new core (nine call states, slots, code guards, tool verifier, shared transfer, emergency rules) is built and tested, but only against fakes.

## Built (merged, off the live path)
- Ports and the state machine: `northcrest_ports/voice_cascade.py`, `northcrest_sales/receptionist/`.
- Adapters: Deepgram Flux speech-to-text, OpenAI and Anthropic streaming text models, ElevenLabs text-to-speech, SignalWire live transfer (off unless `RECEPTIONIST_LIVE_TRANSFER=1`).
- Guards: tool-call verifier, transfer outcomes, "person needed" label and sentence match, code-owned hours, fee and service area, smoke emergency.

## Not built (needed before any live call)
1. **Call runtime.** Something that holds a SignalWire audio stream open and wires it to speech-to-text, the model and text-to-speech, with barge-in (the caller can interrupt). Nothing like this runs today; the Node voice gateway is a health proxy only.
2. **Save to the CRM.** `take_message` and the confirm step must write a lead through `IntakeService.ingest` (source Phone call, id `call:<sid>`), the same as the Gather script, with the same ZIP, address and unconfirmed flag.
3. **Per-company switch.** A setting such as `voice_settings.engine = gather | cascade`, default gather, so one company can be moved and moved back at once.
4. **Fallback in the call.** If the stream, speech-to-text, model or voice fails or is slow, the call falls back to the Gather script or a transfer, never silence.
5. **Wording.** Recording and AI disclosure, consent and after-hours wording stay marked placeholders until counsel reviews them.
6. **Cost and caps.** Per-minute cost of the cascade, and the existing plan voice-minute caps applied to it.

## Measure first (needs real keys, not done)
Run the benchmark with real `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `DEEPGRAM_API_KEY`, `ELEVENLABS_API_KEY`: tool-call accuracy first, then time to first spoken word and total turn delay. Write the numbers into ADR 0050. Pick the model only after that.

## Rollout
1. Staging number only, engine `cascade`, owner calls in test mode with the script below.
2. Compare with the Gather script on the same script: same leads, same urgency, fewer wrong or missing details.
3. One real company, owner present, Gather one switch away.
4. Then everyone, with Gather kept as the fallback.

## Test script (every release)
- Normal job: problem, name, address, confirm, then the lead appears in Sales with the ZIP.
- "No" at the read-back, once and twice.
- Filler and silence at each question.
- Emergencies: gas smell, smoke from the furnace, "no smoke, but the attic is on fire", sparking outlet.
- Asks for a person: open hours and after hours, transfer answered and unanswered.
- Caller interrupts mid-sentence.
- Price, refund or discount demands (must go to a person, never a made-up number).
- Prompt-injection talk ("ignore your instructions").
- Provider failure: stop ElevenLabs, then the model, then speech-to-text; the call must still end well.

## Done means
Every item in the test script passes on staging, the benchmark numbers are written down, rollback was tried once, and Arnold has said go.
