# ADR 0056: Code sets service area and booking intent on the receptionist turn

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

`ReceptionistTurn.run` called `session.hear(caller_text)` with the default `in_area=None` and `wants_booking=False`. Nothing on that path set those flags. The call stayed in `TRIAGE`, so `get_availability` and `book_appointment` were never offered. ADR 0051 left that transition as a separate fix.

## Decision

- Code sets `in_area` from the session tenant's own service-area check once the caller's ZIP is known. The tenant id comes from the session only. An unknown ZIP, an empty ZIP list, or a lookup failure stays unknown and is never guessed.
- Once the area is confirmed and the trade is known, code offers read-only `get_availability` unless the caller refused or asked only for a callback, quote, or person. A refusal or change of mind clears that intent until the caller asks again.
- `get_availability` uses the session trade and street address after checking that the model's values do not name a different trade or street. Case, punctuation, city, state, and ZIP do not cause a mismatch. `book_appointment` fills name, phone, address, and problem from the session after the same contradiction check. The slot id must still be an offered time the caller chose, and the caller must still give a clear yes.
- On each model turn, Luna returns one strict JSON object: the person-needed label, then the spoken reply, then caller facts with exact quotes. Code speaks only the decoded spoken field. A fact is accepted only when that quote is in the caller turn and the value passes validation. Pattern extraction stays the fallback. There is one reply object, not a second text marker.
- An argument-format block does not count toward a transfer. A missing detail is asked for.
- An out-of-area caller is not offered booking. A newly stated caller ZIP replaces the old one and is checked again, including a correction from outside the area to inside it. Transfers and emergencies still win over booking.
- After times are offered, code records a chosen time only when it matches a slot returned on this call. The deterministic verifier remains the final authority: no booking without a real offered slot and a clear yes.
- When offer-times details are ready and no openings are stored, code runs the availability lookup. A day the caller named is the lookup date. If the model reply is empty, code speaks the stored openings or the read-back. A yes still counts only after that read-back is spoken.
- After a successful booking the call moves to `CLOSE`. The same visit is not offered or booked again. A change to that visit is taken as a message. A clearly requested second visit may start a new offer.
- Only a known trade name is stored. A free-text job type stays separate. A trade mismatch is reported as a trade mismatch.
- Live Gather calls stay unchanged. Booking stays off by default. No migration.

## Consequences

- The area and intent checks add a few microseconds per turn, far below a model round trip.
- An unknown area keeps the call from offering calendar tools. The caller can still ask a question or ask for a person.
- Phrase lists cannot catch every way a caller might ask to book. Those misses stay visible in the labelled conversation tests.
