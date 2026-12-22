# ADR 0041: Code answers hours, visit fees, and service areas

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The live benchmark showed the model often skips a lookup when the caller asks about hours, a visit fee, or a service area. Those answers live in company settings. Leaving them to the model produced missed tools and invented claims.

## Decision

- Code answers hours, a configured visit fee, and a service-area check from company settings.
- A missing setting means the receptionist says the fact is unknown and offers a person. It does not invent the answer.
- A price quote beyond the configured visit fee goes to a person.
- The model still phrases the rest of the call. Live Gather calls stay unchanged.

## Consequences

- The model no longer has to remember to look up these three facts.
- A later knowledge lookup can cover questions that are not in these settings. Until then, an answer that is not in company knowledge is still only a model-triggered transfer unless it matches another code rule.
