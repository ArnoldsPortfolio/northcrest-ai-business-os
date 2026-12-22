"""Caller visit intent. Code decides from what was heard."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

_LOG = logging.getLogger("northcrest.receptionist.intent")

OPERATOR_MESSAGES: dict[str, str] = {
    "wants_booking": "The caller wants a visit, so availability may be offered.",
    "refused_booking": "The caller refused a visit, so booking intent is cleared.",
    "callback_only": "The caller asked only for a callback, so booking tools stay closed.",
    "quote_only": "The caller asked only for a quote, so booking tools stay closed.",
    "person_only": "The caller asked for a person, so booking tools stay closed.",
    "no_booking_request": "The caller did not ask for a visit.",
}

_ASKED = re.compile(
    r"\b("
    r"book(?:ing)?|"
    r"schedule|"
    r"appointment|"
    r"on the calendar|"
    r"service call|"
    r"visit|"
    r"come (?:out|by|over)|"
    r"swing by|"
    r"stop by|"
    r"send (?:someone|somebody|a technician|a tech)|"
    r"need (?:a |an )?(?:technician|tech|someone|somebody)|"
    r"get (?:someone|somebody) out"
    r")\b",
    re.I,
)
_REFUSED = re.compile(
    r"("
    r"\b(?:don't|do not|dont|never|not)\b.{0,32}\b(?:book|schedule|appointment|visit|come out|come by)\b|"
    r"\bno appointment\b|"
    r"\brather not\b.{0,16}\b(?:book|schedule|visit)\b|"
    r"\bchanged my mind\b|"
    r"\bcancel(?:led)? (?:the |that |this )?(?:visit|appointment|booking)\b|"
    r"\bdo not want (?:a |an )?(?:visit|appointment|booking)\b"
    r")",
    re.I,
)
_CALLBACK = re.compile(
    r"\b("
    r"call(?: me)? back|"
    r"callback|"
    r"just call|"
    r"only (?:a |the )?call|"
    r"don't send anyone|"
    r"do not send anyone|"
    r"no visit|"
    r"just a callback"
    r")\b",
    re.I,
)
_QUOTE = re.compile(r"\b(quote|estimate|how much|the price|a price)\b", re.I)
_HOLD = re.compile(r"\b(hold off|don't book|do not book|not book)\b", re.I)
_NUMBER_FIX = re.compile(r"\b(callback number|number is wrong|wrong number)\b", re.I)
_PERSON = re.compile(r"\b(person|representative|operator|human|manager|transfer me)\b", re.I)


@dataclass(frozen=True)
class BookingIntent:
    """Whether this call should offer a visit.

    Attributes:
        wants_booking: True when a visit may be offered.
        status: Stable status code for logs and tests.
        message: Operator message for this path. Not spoken to the caller.
    """

    wants_booking: bool
    status: str
    message: str


def booking_intent(
    text: str,
    *,
    already: bool = False,
    trade_known: bool = False,
    closed: bool = False,
) -> BookingIntent:
    """Decide visit intent from the latest caller utterance.

    Args:
        text: The latest caller utterance. Empty text is not a new request.
        already: True when this call already recorded visit intent.
        trade_known: True when the trade is already collected. A known trade
            defaults to a visit unless the caller refused or asked only for a
            callback, quote, or person.
        closed: True when a refusal, callback, quote, or person request already
            closed booking. A later neutral turn stays closed until the caller
            clearly asks for a visit.

    Returns:
        The updated intent. A refusal or change of mind clears intent until the
        caller asks again.
    """
    heard = str(text or "").strip()
    blocked = _blocked_intent(heard)
    if blocked is not None:
        _LOG.info("receptionist intent %s %s", blocked.status, blocked.message)
        return blocked
    if heard and _HOLD.search(heard):
        result = BookingIntent(False, "refused_booking", OPERATOR_MESSAGES["refused_booking"])
        _LOG.info("receptionist intent %s %s", result.status, result.message)
        return result
    if heard and _ASKED.search(heard):
        result = BookingIntent(True, "wants_booking", OPERATOR_MESSAGES["wants_booking"])
        _LOG.info("receptionist intent %s %s", result.status, result.message)
        return result
    if closed:
        result = BookingIntent(False, "booking_closed", OPERATOR_MESSAGES["no_booking_request"])
        _LOG.info("receptionist intent booking_closed Booking stays closed until the caller asks for a visit.")
        return result
    if already or trade_known:
        result = BookingIntent(True, "wants_booking", OPERATOR_MESSAGES["wants_booking"])
        _LOG.info("receptionist intent %s %s", result.status, result.message)
        return result
    result = BookingIntent(False, "no_booking_request", OPERATOR_MESSAGES["no_booking_request"])
    _LOG.info("receptionist intent %s %s", result.status, result.message)
    return result


def _blocked_intent(heard: str) -> BookingIntent | None:
    """Return a cleared intent when the caller refused or asked for something else.

    Args:
        heard: The latest caller utterance.

    Returns:
        A cleared intent, or None when this utterance does not close booking.
    """
    if not heard:
        return None
    if _REFUSED.search(heard):
        return BookingIntent(False, "refused_booking", OPERATOR_MESSAGES["refused_booking"])
    if _CALLBACK.search(heard) and not _NUMBER_FIX.search(heard):
        return BookingIntent(False, "callback_only", OPERATOR_MESSAGES["callback_only"])
    if _QUOTE.search(heard) and not _ASKED.search(heard):
        return BookingIntent(False, "quote_only", OPERATOR_MESSAGES["quote_only"])
    if _PERSON.search(heard):
        return BookingIntent(False, "person_only", OPERATOR_MESSAGES["person_only"])
    return None
