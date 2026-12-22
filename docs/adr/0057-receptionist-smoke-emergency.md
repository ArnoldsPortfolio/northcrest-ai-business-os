# ADR 0057: Code treats reported smoke as a receptionist emergency

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The conversation-core emergency gate matches a fixed phrase list. "Smoke coming from the furnace" did not match, so the call stayed on the ordinary path. Live Gather calls use a separate emergency-word list and are unchanged.

## Decision

- Code treats current smoke from equipment or the building as an emergency. When it is unclear whether smoke is happening now inside the building, the call is treated as an emergency.
- A negated smoke or fire mention, a past smoke event, an outside source such as a grill or wildfire, and a detector sounding with no smoke, heat, or burning cue stay ordinary turns.
- A detector sounding with smoke, heat, or a burning smell stays an emergency. A carbon monoxide alarm stays an emergency.
- A denial covers only its own clause. "No smoke, but my attic is on fire" and "no smoke yesterday but now there is smoke" stay emergencies.
- The spoken safety line is unchanged. This change only affects detection in the conversation core.

## Consequences

- A smoke report enters `EMERGENCY` before booking or transfer talk continues.
- Detection still cannot catch every paraphrase that avoids smoke words.
