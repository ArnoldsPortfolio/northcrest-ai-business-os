# ADR 0052: Code sets service area and booking intent on the receptionist turn

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

`ReceptionistTurn.run` called `session.hear(caller_text)` with the default `in_area=None` and `wants_booking=False`. Nothing on that path set those flags. The call stayed in `TRIAGE`, so `get_availability` and `book_appointment` were never offered. ADR 0051 left that transition as a separate fix.

## Decision

- Code sets `in_area` from the session tenant's own service-area check once the caller's ZIP is known. The tenant id comes from the session only. An unknown ZIP, an empty ZIP list, or a lookup failure stays unknown and is never guessed.
- Code sets `wants_booking` when the caller asks to book. A question alone does not. A refusal clears the intent.
- An out-of-area caller is not offered booking. A corrected ZIP is checked again. Transfers and emergencies still win over booking.
- After times are offered, code records a chosen time only when it matches a slot returned on this call. The deterministic verifier remains the final authority: no booking without a real offered slot and a clear yes.
- Live Gather calls stay unchanged. Booking stays off by default. No migration.

## Consequences

- The area and intent checks add a few microseconds per turn, far below a model round trip.
- An unknown area keeps the call from offering calendar tools. The caller can still ask a question or ask for a person.
- Phrase lists cannot catch every way a caller might ask to book. Those misses stay visible in the labelled conversation tests.
