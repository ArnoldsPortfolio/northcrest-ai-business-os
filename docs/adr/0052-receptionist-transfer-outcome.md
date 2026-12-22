# ADR 0052: Receptionist transfer outcome correctness

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

Shared transfer control already let the model or code start a handoff. Three outcomes were wrong. An unanswered transfer whose callback message failed to save still spoke the hold line, which promised a person who was not coming. The transfer port was called before the hold line was announced, so a live caller would hear ringing first. An emergency spoke the safety line and stopped, without escalating to a person.

## Decision

- `CallSession.begin_transfer` is the only entry. A model tool call, a code trigger, a verifier-required transfer, and an emergency after the safety line all run that path.
- A transfer starts at most once per call at a time. A second request returns the first plan and does not dial again.
- `TransferControl` announces the hold line, then calls the port, then handles the result.
- If nobody answers and the message saves, the caller hears the hold line and then the callback line.
- If nobody answers and the message does not save, the caller hears an honest follow-up line. The outcome status is `needs_follow_up`. The hold line is not reused as a false promise.
- An emergency speaks the existing safety wording alone, before the dial. The wording is unchanged. The hold line is not spoken, because telling a caller who may be in danger to please hold could keep them in an unsafe place. After that line, code starts the shared transfer. If nobody answers and the message saves, the existing callback line follows the safety line. If the message does not save, the emergency follow-up line follows: "Nobody is free to take the call, and I could not save a message. Once you are safe, please call us back." The ordinary stay-on-the-line follow-up is not used on an emergency.
- After the safety line, the shared transfer path moves the call from `EMERGENCY` to `TRANSFER`. That exit already exists so the on-call handoff can run. The emergency flag stays set for the rest of the call, no tools are offered, and booking cannot resume. `run_tool` refuses every model-requested tool while that flag is set. The code-owned on-call transfer and message save still run.
- Transfer tool results include `answered`, `status`, `saved`, and `needs_follow_up` so a later verifier can treat them as truth.
- Live Gather calls stay unchanged.

## Consequences

- The conversation core now matches the transfer spec before any live SignalWire adapter is added.
- A failed save is visible to operators through the follow-up status. It is not hidden behind a hold promise.
- The live Gather script in `voice.py` is not on this path.
