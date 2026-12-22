# ADR 0053: SignalWire live transfer behind receptionist ports

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The conversation core can start a transfer, but the transfer port was still an in-memory fake. Live Gather calls already dial `voice_settings.transfer_number`. The rebuild needs the same tenant number, a press-1 accept so voicemail does not count, and structured results the verifier can treat as truth. The streaming audio bridge is not built yet.

## Decision

- `LiveTransfer` implements the conversation-core transfer flow behind `TransferPort`. `SignalWireLiveTransfer` is the adapter. It does not depend on the future audio bridge. It builds TwiML `Dial` with a 20 second timeout and a whisper URL.
- The dialed number comes from that company's `voice_settings.transfer_number`. The tenant comes from the verified call. A model argument cannot supply the number.
- The human hears a code-built summary. Unknown slots are spoken as unknown. The human must press 1 to accept. No digit, a wrong digit, no answer, busy, failed dial, missing number, caller hangup, and a declined accept all return to the caller and save a callback message.
- Status is stored as `requested`, `ringing`, `accepted`, or `failed`, idempotently by call id. Duplicate or late webhooks do not change a terminal row.
- Hours follow the live Gather rule: a non-urgent transfer dials only while the office is open and a transfer number is set. An emergency may dial at any hour. After hours, a request for a person takes a message.
- Webhook routes check `X-SignalWire-Signature` the same way as the existing SignalWire routes. The routes stay off unless `RECEPTIONIST_LIVE_TRANSFER=1`.
- Live Gather paths in `voice.py` are unchanged. The conversation core is still not on the live call path.
- If a core-transfer dial is unanswered and the callback message does not save, an emergency speaks the emergency follow-up. Ordinary transfers keep the existing stay-on-the-line follow-up. The saved-message line is unchanged.

## Consequences

- A later cutover can turn the flag on without rewriting transfer control.
- Without a real phone call, press-1, voicemail, and the audio bridge remain unproven on the carrier.
- Migration `0071_receptionist_call_transfers` revises `0070_sub_checkout_sessions`, the current head on main.
