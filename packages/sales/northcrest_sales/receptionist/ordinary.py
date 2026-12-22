"""Facts code already knows before a person-needed label may transfer."""

from __future__ import annotations

import re

from northcrest_sales.receptionist.guards import TransferCue, phrase_is_affirmed

_VISIT = re.compile(
    r"\b((?:send|dispatch) (?:a |an |the )?(?:plumber|technician|tech|someone|somebody)|"
    r"get (?:someone|somebody|a plumber|a technician|a tech) out|"
    r"(?:someone|somebody|a plumber|a technician) (?:to )?come out|"
    r"come out(?: today| tomorrow| this afternoon)?)\b",
    re.I,
)
_BOOKING = re.compile(
    r"\b(book|booking|schedule|reschedule|cancel)\b|"
    r"\b(move|moving|change|changing|push) (?:the |my )?(?:\w+\s+){0,3}(?:visit|appointment|service|booking)\b",
    re.I,
)
_SETTINGS = re.compile(
    r"\b(visit fee|service[- ]call fee|service[- ]call charge|service fee|trip fee|payment methods?|"
    r"pay by|credit card|financing|licensed|licensing|insured|insurance)\b",
    re.I,
)
_MESSAGE = re.compile(
    r"\b(call me back|callback|call back|leave a (?:note|message)|take a message)\b",
    re.I,
)
_DECLINED = re.compile(
    r"\b(not calling about|not asking about|not looking for|no questions? about)\b",
    re.I,
)
_DIAGNOSIS = re.compile(
    r"\b(why (?:is|does|did|won't|will not|isn't|is not)|what(?:'s| is) wrong|"
    r"what(?:'s| is) causing|what(?:'s| is) going on with)\b",
    re.I,
)
_QUOTE = re.compile(
    r"\b(quote|estimate|how much (?:to|for|would)|price (?:to|for)|cost to)\b",
    re.I,
)


def asks_for_person(text: str) -> bool:
    """Return whether the caller explicitly asked to talk to a person.

    Args:
        text: The caller utterance.

    Returns:
        True when a live-person request is affirmed.
    """
    return TransferCue().wants_human(text)


def diagnosis_question(text: str) -> bool:
    """Return whether the caller asked why something is happening or what is wrong.

    Args:
        text: The caller utterance.

    Returns:
        True for a cause or fault question that is not only a visit request.
    """
    heard = str(text or "")
    if not _DIAGNOSIS.search(heard):
        return False
    return not visit_request(heard)


def visit_request(text: str) -> bool:
    """Return whether the caller asked for a technician or visit, not a live person.

    Args:
        text: The caller utterance.

    Returns:
        True when the caller wants someone to come out or to change a booking.
    """
    heard = str(text or "")
    if asks_for_person(heard):
        return False
    return bool(_VISIT.search(heard) or _booking_change(heard))


def settings_question(text: str, published_fee: str = "") -> bool:
    """Return whether the caller asked for a company-settings fact.

    Args:
        text: The caller utterance.
        published_fee: The configured visit fee, if any.

    Returns:
        True for a visit fee, payment, financing, licensing, or insurance question.
        A quote for a specific repair is not a settings question.
    """
    heard = str(text or "")
    if _QUOTE.search(heard) and not _SETTINGS.search(heard):
        return False
    if published_fee and published_fee.lower() in heard.lower() and "visit" in heard.lower():
        return True
    if _SETTINGS.search(heard):
        return True
    low = heard.lower()
    return ("how much" in low or "what do you charge" in low) and "visit" in low


def message_request(text: str) -> bool:
    """Return whether the caller asked for a callback or to leave a note.

    Args:
        text: The caller utterance.

    Returns:
        True when the caller wants a message taken, not a live transfer.
    """
    heard = str(text or "")
    if asks_for_person(heard):
        return False
    return bool(_MESSAGE.search(heard))


def declined_topic(text: str) -> bool:
    """Return whether the caller said what they are not calling about.

    Args:
        text: The caller utterance.

    Returns:
        True when the utterance declines a topic and does not later ask for a person.
    """
    heard = str(text or "")
    if asks_for_person(heard):
        return False
    return bool(_DECLINED.search(heard))


def ordinary_turn(text: str, published_fee: str = "") -> bool:
    """Return whether known facts say this turn does not need a live person.

    Args:
        text: The caller utterance.
        published_fee: The configured visit fee, if any.

    Returns:
        True for a visit, booking change, settings question, callback, or declined topic.
        An explicit request for a person is never ordinary.
    """
    heard = str(text or "")
    if not heard or asks_for_person(heard):
        return False
    if diagnosis_question(heard):
        return False
    if _QUOTE.search(heard) and not settings_question(heard, published_fee):
        return False
    if _affirmed_judgment(heard):
        return False
    return visit_request(heard) or settings_question(heard, published_fee) or message_request(heard) or declined_topic(heard)


def _booking_change(text: str) -> bool:
    """Return whether the caller is booking, moving, or cancelling a visit.

    Args:
        text: The caller utterance.

    Returns:
        True when booking words appear and the caller did not ask for a live person.
    """
    return bool(_BOOKING.search(text)) and not asks_for_person(text)


def _affirmed_judgment(text: str) -> bool:
    """Return whether the caller affirmed a topic that still needs a person.

    Args:
        text: The caller utterance.

    Returns:
        True for an affirmed refund, billing, complaint, warranty, quote, or job-status topic.
    """
    topics = ("refund", "billing", "complaint", "warranty", "guarantee", "quote", "job status")
    return any(phrase_is_affirmed(text, topic) for topic in topics)
