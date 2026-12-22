# ADR 0044: Receptionist transfer outcome correctness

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
- An emergency still speaks the existing safety wording first. The wording is unchanged. After that line, code starts the shared transfer.
- Transfer tool results include `answered`, `status`, `saved`, and `needs_follow_up` so a later verifier can treat them as truth.
- Live Gather calls stay unchanged.

## Consequences

- The conversation core now matches the transfer spec before any live SignalWire adapter is added.
- A failed save is visible to operators through the follow-up status. It is not hidden behind a hold promise.
- The live Gather script in `voice.py` is not on this path.
