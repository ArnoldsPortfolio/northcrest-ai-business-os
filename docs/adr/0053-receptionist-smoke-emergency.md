# ADR 0053: Code treats reported smoke as a receptionist emergency

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The conversation-core emergency gate matches a fixed phrase list. "Smoke coming from the furnace" did not match, so the call stayed on the ordinary path. Live Gather calls use a separate emergency-word list and are unchanged.

## Decision

- Code treats reported smoke from equipment or the building as an emergency.
- A negated smoke mention, a smoke-detector or smoke-alarm mention, and a near-miss stay ordinary turns.
- The spoken safety line is unchanged. This change only affects detection in the conversation core.

## Consequences

- A smoke report enters `EMERGENCY` before booking or transfer talk continues.
- Detection still cannot catch every paraphrase that avoids smoke words.
