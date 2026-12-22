"""Fill book_appointment arguments from the trusted session details."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from northcrest_sales.receptionist.availability import address_contradicts, trade_contradicts
from northcrest_sales.receptionist.extract import trade_from_text

_LOG = logging.getLogger("northcrest.receptionist.booking")

OPERATOR_MESSAGES: dict[str, str] = {
    "booking_filled": "Booking arguments were filled from the session details.",
    "booking_name_mismatch": "The proposed caller name does not match the name collected on this call.",
    "booking_phone_mismatch": "The proposed callback number does not match the number collected on this call.",
    "booking_address_mismatch": "The proposed address names a different street than the one collected from the caller.",
    "booking_problem_mismatch": "The proposed problem names a different trade than the one collected from the caller.",
    "booking_missing_name": "The call has no collected caller name, so the booking cannot be filled.",
    "booking_missing_phone": "The call has no collected callback number, so the booking cannot be filled.",
    "booking_missing_address": "The call has no collected street address, so the booking cannot be filled.",
    "booking_missing_problem": "The call has no collected problem, so the booking cannot be filled.",
}


@dataclass(frozen=True)
class BookingFill:
    """Trusted booking arguments, or a contradiction.

    Attributes:
        allowed: True when the tool may run with the filled arguments.
        caller_name: The session caller name.
        callback_phone: The session callback number.
        street_address: The session street address.
        problem: The session problem summary.
        reason_code: Stable code for this path.
        message: Operator message. Not spoken to the caller.
    """

    allowed: bool
    caller_name: str
    callback_phone: str
    street_address: str
    problem: str
    reason_code: str
    message: str


def fill_booking_arguments(
    *,
    caller_name: str,
    callback_phone: str,
    street_address: str,
    problem: str,
    trade: str,
    proposed_name: str,
    proposed_phone: str,
    proposed_address: str,
    proposed_problem: str,
    name_from_quote: bool = True,
    trade_weak: bool = False,
) -> BookingFill:
    """Fill booking arguments from the session after a contradiction check.

    Args:
        caller_name: The name collected from the caller.
        callback_phone: The callback number collected from the caller.
        street_address: The street address collected from the caller.
        problem: The problem collected from the caller.
        trade: The trade collected from the caller.
        proposed_name: The caller name proposed by the model.
        proposed_phone: The callback number proposed by the model.
        proposed_address: The street address proposed by the model.
        proposed_problem: The problem proposed by the model.
        name_from_quote: True when the stored name came from a caller quote.
        trade_weak: True when the stored trade came only from a weak symptom cue.

    Returns:
        Allowed filled arguments, or a blocked result when the model names a
        different person, number, street, or trade. Extra ZIP, city, or a
        reworded problem does not contradict. Missing session details stay blocked.
        A weak symptom cue does not block a known trade the model named.
    """
    session_name = str(caller_name or "").strip()
    session_phone = str(callback_phone or "").strip()
    session_street = str(street_address or "").strip()
    session_problem = str(problem or "").strip()
    missing = _missing_detail(session_name, session_phone, session_street, session_problem)
    if missing is not None:
        return missing
    contradicted = _contradiction(
        session_name,
        session_phone,
        session_street,
        session_problem,
        trade,
        proposed_name,
        proposed_phone,
        proposed_address,
        proposed_problem,
        name_from_quote,
        trade_weak,
    )
    if contradicted is not None:
        return contradicted
    _LOG.info("receptionist booking booking_filled %s", OPERATOR_MESSAGES["booking_filled"])
    return BookingFill(
        True,
        session_name,
        session_phone,
        session_street,
        session_problem,
        "booking_filled",
        OPERATOR_MESSAGES["booking_filled"],
    )


def _missing_detail(name: str, phone: str, street: str, problem: str) -> BookingFill | None:
    """Return a blocked fill when a required session detail is missing.

    Args:
        name: Collected caller name.
        phone: Collected callback number.
        street: Collected street address.
        problem: Collected problem summary.

    Returns:
        A blocked fill, or None when every required detail is present.
    """
    if not name:
        return _blocked("booking_missing_name")
    if not phone:
        return _blocked("booking_missing_phone")
    if not street:
        return _blocked("booking_missing_address")
    if not problem:
        return _blocked("booking_missing_problem")
    return None


def _contradiction(
    name: str,
    phone: str,
    street: str,
    problem: str,
    trade: str,
    proposed_name: str,
    proposed_phone: str,
    proposed_address: str,
    proposed_problem: str,
    name_from_quote: bool = True,
    trade_weak: bool = False,
) -> BookingFill | None:
    """Return a blocked fill when a proposed value names a different detail.

    Args:
        name: Collected caller name.
        phone: Collected callback number.
        street: Collected street address.
        problem: Collected problem summary.
        trade: Collected trade.
        proposed_name: Model caller name.
        proposed_phone: Model callback number.
        proposed_address: Model street address.
        proposed_problem: Model problem.

    Returns:
        A blocked fill, or None when no proposed value contradicts the session.
    """
    if name_from_quote and _name_contradicts(name, proposed_name):
        return _logged_block("booking_name_mismatch")
    if _phone_contradicts(phone, proposed_phone):
        return _logged_block("booking_phone_mismatch")
    if address_contradicts(street, proposed_address):
        return _logged_block("booking_address_mismatch")
    if _problem_contradicts(trade, problem, proposed_problem, trade_weak):
        return _logged_block("booking_problem_mismatch")
    return None


def _name_contradicts(session_name: str, proposed: str) -> bool:
    """Return whether the proposed name is a different person.

    Args:
        session_name: The collected caller name.
        proposed: The model caller name. Empty does not contradict.

    Returns:
        True when the proposed name shares no name part with the collected name.
    """
    heard = _folded(proposed)
    collected = _folded(session_name)
    if not heard or not collected:
        return False
    if heard == collected or heard in collected or collected in heard:
        return False
    heard_parts = set(heard.split())
    collected_parts = set(collected.split())
    return heard_parts.isdisjoint(collected_parts)


def _phone_contradicts(session_phone: str, proposed: str) -> bool:
    """Return whether the proposed callback number is a different number.

    Args:
        session_phone: The collected callback number.
        proposed: The model callback number. Empty does not contradict.

    Returns:
        True when both values have digits and those digits differ.
    """
    collected = _digits(session_phone)
    heard = _digits(proposed)
    if not collected or not heard:
        return False
    return collected != heard


def _problem_contradicts(trade: str, problem: str, proposed: str, trade_weak: bool = False) -> bool:
    """Return whether the proposed problem names a different trade.

    Args:
        trade: The collected trade.
        problem: The collected problem summary.
        proposed: The model problem. Empty or a rewording does not contradict.
        trade_weak: True when the stored trade came only from a weak symptom cue.

    Returns:
        True only when the proposal clearly names another trade. A weak cue
        does not contradict a known trade. An unknown job type is not a trade.
    """
    heard = str(proposed or "").strip()
    if not heard:
        return False
    session_trade = str(trade or "").strip()
    if session_trade not in {"hvac", "plumbing", "electrical", "roofing", "pest"}:
        session_trade = trade_from_text(problem) or session_trade
    if not session_trade:
        return False
    if trade_weak and not trade_contradicts(session_trade, heard):
        return False
    if trade_weak and _known_trade(heard):
        return False
    return trade_contradicts(session_trade, heard)


def _known_trade(value: str) -> bool:
    """Return whether the text names one closed trade.

    Args:
        value: A model job type or problem.

    Returns:
        True when the text maps to one known trade name.
    """
    folded = str(value or "").strip().lower()
    return folded in {"hvac", "plumbing", "electrical", "roofing", "pest"} or bool(trade_from_text(value))


def _folded(value: str) -> str:
    """Fold text for comparison.

    Args:
        value: Raw text.

    Returns:
        Lowercased text with collapsed whitespace.
    """
    return " ".join(str(value or "").casefold().split())


def _digits(value: str) -> str:
    """Keep only the digits in a phone value.

    Args:
        value: A phone string that may include spaces or punctuation.

    Returns:
        The digit characters, or an empty string when none are present.
    """
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _logged_block(reason_code: str) -> BookingFill:
    """Log and build a blocked booking fill.

    Args:
        reason_code: The stable reason code.

    Returns:
        A fill result that must not run the tool.
    """
    _LOG.info("receptionist booking %s %s", reason_code, OPERATOR_MESSAGES[reason_code])
    return _blocked(reason_code)


def _blocked(reason_code: str) -> BookingFill:
    """Build a blocked booking fill.

    Args:
        reason_code: The stable reason code.

    Returns:
        A fill result that must not run the tool.
    """
    return BookingFill(False, "", "", "", "", reason_code, OPERATOR_MESSAGES[reason_code])
