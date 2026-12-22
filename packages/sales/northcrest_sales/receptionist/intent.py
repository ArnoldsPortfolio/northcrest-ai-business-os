"""Caller booking intent. Code decides from what was heard."""

from __future__ import annotations

import re
from dataclasses import dataclass

OPERATOR_MESSAGES: dict[str, str] = {
    "wants_booking": "The caller asked to book, so booking intent is recorded.",
    "refused_booking": "The caller refused booking, so booking intent is cleared.",
    "no_booking_request": "The caller did not ask to book.",
}

_ASKED = re.compile(
    r"\b("
    r"book(?:ing)?|"
    r"schedule|"
    r"appointment|"
    r"on the calendar|"
    r"service call|"
    r"set up a visit|"
    r"come out|"
    r"send (?:someone|a technician|a tech)"
    r")\b",
    re.I,
)
_REFUSED = re.compile(
    r"\b(?:don't|do not|dont|never)\b.{0,24}\b(?:book|schedule|appointment|come out)\b",
    re.I,
)


@dataclass(frozen=True)
class BookingIntent:
    """Whether the caller asked to book on this call.

    Attributes:
        wants_booking: True when booking was asked for and not refused.
        status: Stable status code for logs and tests.
        message: Operator message for this path. Not spoken to the caller.
    """

    wants_booking: bool
    status: str
    message: str


def booking_intent(text: str, *, already: bool = False) -> BookingIntent:
    """Decide booking intent from the latest caller utterance.

    Args:
        text: The latest caller utterance. Empty text is not a booking request.
        already: True when this call already recorded a booking request.

    Returns:
        The updated intent. A refusal clears a prior request. A question alone
        does not create one.
    """
    heard = str(text or "").strip()
    if heard and _REFUSED.search(heard):
        return BookingIntent(False, "refused_booking", OPERATOR_MESSAGES["refused_booking"])
    if heard and _ASKED.search(heard):
        return BookingIntent(True, "wants_booking", OPERATOR_MESSAGES["wants_booking"])
    if already:
        return BookingIntent(True, "wants_booking", OPERATOR_MESSAGES["wants_booking"])
    return BookingIntent(False, "no_booking_request", OPERATOR_MESSAGES["no_booking_request"])
