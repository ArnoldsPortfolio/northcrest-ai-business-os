# Charter: Personal Assistant Agent

The Personal Assistant Agent talks with the business owner inside the desk. A dispatcher may chat and read. A technician and a platform admin may not. It is not the voice receptionist and it is not one of F1–F23.

## Phase 1, what it does now

- Answers one text turn at a time on the desk panel and on `/assistant`.
- Reads this tenant's fleet through `FleetReadPort`: counts, quotes, invoices, appointments, escalations, leads, metrics, and activity. Customer names, phones, and emails are not put in the prompt.
- Uses `gpt-6-luna` through the Responses API when `OPENAI_API_KEY` is set. The model name comes from `ASSISTANT_MODEL`. An empty key uses a scripted reply that quotes the fleet counts and the largest waiting quote. The scripted reply does not call the network.
- May call read-only tools, at most six per turn. It does not send SMS or email, change a price, book, refund, or edit settings.
- After the reply, shows up to three next steps taken from open work: a quote waiting for review, an invoice with a balance, an open escalation. Amounts come from those rows. Approving or rejecting a step is not available yet. Nothing in this phase contacts a customer.
- Stores the transcript text. It does not store audio. Recording stays off.
- Speaks an assistant reply with ElevenLabs when `ELEVENLABS_API_KEY` is set on the API host. The model comes from `ELEVENLABS_MODEL_ID` (default `eleven_multilingual_v2`). The voice comes from `ELEVENLABS_VOICE_ID` (default Hailey). An empty key reports voice unavailable, and the desk uses the browser's speech synthesis. The key is not sent to the browser. A character cap and a per-tenant rate limit protect the vendor account.
- Listens when the owner or dispatcher presses Listen, or when that user has turned on "Auto-activate assistant when the app opens". The transcript is a normal chat turn. The browser's speech recognition is the voice-in path. A missing recognizer or a blocked microphone is shown, not hidden. Audio is not stored.
- Sits at the top of the Agents tab. Department agents and their sub-agents use the same chat and voice path with their own prompt and tools. A department stays off until Settings turns it on.

## Later, not this phase

Memory, learning from approvals, the event worker, quiet-hour holds, push-to-talk capture, and the cost cap are specified and not wired. A voice picker is not on the screen yet. The catalog already rejects an id it does not list.

## Words

Internal, short, and specific. No customer-facing legal text. Seeded names stay fictional. Fleet figures in a mock reply are copied from the database, not invented.
