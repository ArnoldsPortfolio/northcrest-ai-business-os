"""Match get_availability arguments to the trusted session trade and address."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from northcrest_sales.receptionist.extract import trade_from_text, trades_from_text

_LOG = logging.getLogger("northcrest.receptionist.availability")

OPERATOR_MESSAGES: dict[str, str] = {
    "availability_filled": "Availability arguments were filled from the session trade and address.",
    "availability_trade_mismatch": "The proposed job type names a different trade than the one collected from the caller.",
    "availability_address_mismatch": "The proposed address names a different street than the one collected from the caller.",
    "availability_missing_trade": "The call has no collected trade, so availability cannot be filled.",
    "availability_missing_address": "The call has no collected street address, so availability cannot be filled.",
}

_PUNCT = re.compile(r"[^\w\s]")
_ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
_STATE = re.compile(
    r"\b(?:al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|"
    r"mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy|"
    r"alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|"
    r"georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|"
    r"maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|"
    r"nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|"
    r"ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|"
    r"tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming)\b",
    re.I,
)
_SUFFIX = {
    "street": "st",
    "st": "st",
    "avenue": "ave",
    "ave": "ave",
    "road": "rd",
    "rd": "rd",
    "drive": "dr",
    "dr": "dr",
    "lane": "ln",
    "ln": "ln",
    "court": "ct",
    "ct": "ct",
    "boulevard": "blvd",
    "blvd": "blvd",
    "way": "way",
    "place": "pl",
    "pl": "pl",
    "circle": "cir",
    "cir": "cir",
    "terrace": "ter",
    "ter": "ter",
    "parkway": "pkwy",
    "pkwy": "pkwy",
}


@dataclass(frozen=True)
class AvailabilityFill:
    """Trusted availability arguments, or a contradiction.

    Attributes:
        allowed: True when the tool may run with the filled arguments.
        job_type: The session trade to send to the tool.
        address: The session street address to send to the tool.
        reason_code: Stable code for this path.
        message: Operator message. Not spoken to the caller.
    """

    allowed: bool
    job_type: str
    address: str
    reason_code: str
    message: str


def fill_availability_arguments(
    *,
    trade: str,
    street_address: str,
    job_type: str,
    address: str,
    trade_weak: bool = False,
) -> AvailabilityFill:
    """Fill availability arguments from the session after a contradiction check.

    Args:
        trade: The trade collected from the caller.
        street_address: The street address collected from the caller.
        job_type: The job type proposed by the model.
        address: The address proposed by the model.

    Returns:
        Allowed filled arguments, or a blocked result when the model names a
        different trade or street. Case, punctuation, city, state, and ZIP are
        ignored. Missing session details stay blocked.
    """
    session_trade = str(trade or "").strip()
    session_street = str(street_address or "").strip()
    if not session_trade:
        return _blocked("availability_missing_trade")
    if not session_street:
        return _blocked("availability_missing_address")
    if _trade_contradicts(session_trade, job_type) and not (trade_weak and _model_trade_wins(job_type)):
        _LOG.info("receptionist availability availability_trade_mismatch %s", OPERATOR_MESSAGES["availability_trade_mismatch"])
        return _blocked("availability_trade_mismatch")
    if _address_contradicts(session_street, address):
        _LOG.info("receptionist availability availability_address_mismatch %s", OPERATOR_MESSAGES["availability_address_mismatch"])
        return _blocked("availability_address_mismatch")
    _LOG.info("receptionist availability availability_filled %s", OPERATOR_MESSAGES["availability_filled"])
    chosen = session_trade
    if trade_weak and _trade_contradicts(session_trade, job_type) and _model_trade_wins(job_type):
        chosen = _canonical_trade(job_type)
    return AvailabilityFill(True, chosen, session_street, "availability_filled", OPERATOR_MESSAGES["availability_filled"])


def availability_arguments_agree(trade: str, street_address: str, job_type: str, address: str) -> bool:
    """Return whether proposed availability arguments agree with the session.

    Args:
        trade: The collected trade.
        street_address: The collected street address.
        job_type: The proposed job type.
        address: The proposed address.

    Returns:
        True when the proposal does not contradict the session values.
    """
    return fill_availability_arguments(
        trade=trade,
        street_address=street_address,
        job_type=job_type,
        address=address,
    ).allowed


def trade_contradicts(session_trade: str, proposed: str) -> bool:
    """Return whether the proposed job type names a different trade.

    Args:
        session_trade: The collected trade.
        proposed: The model job type or problem. Empty does not contradict.

    Returns:
        True only when the proposal clearly names another trade. An ambiguous
        proposal that still includes the session trade does not contradict.
    """
    return _trade_contradicts(session_trade, proposed)


def address_contradicts(session_street: str, proposed: str) -> bool:
    """Return whether the proposed address names a different street.

    Args:
        session_street: The collected street address.
        proposed: The model address. Empty does not contradict.

    Returns:
        True only when the proposal has a different house number or street name.
    """
    return _address_contradicts(session_street, proposed)


def _model_trade_wins(proposed: str) -> bool:
    """Return whether the model named one closed trade.

    Args:
        proposed: The model job type.

    Returns:
        True when the proposal is one known trade. A weak session word does
        not block that lookup.
    """
    return _canonical_trade(proposed) in {"hvac", "plumbing", "electrical", "roofing", "pest"}


def _trade_contradicts(session_trade: str, proposed: str) -> bool:
    """Return whether the proposed job type names a different trade.

    Args:
        session_trade: The collected trade.
        proposed: The model job type. Empty does not contradict.

    Returns:
        True only when the proposal clearly names another trade.
    """
    heard = str(proposed or "").strip()
    if not heard:
        return False
    session_canon = _canonical_trade(session_trade)
    found = trades_from_text(heard)
    if len(found) > 1:
        return session_canon not in found
    if len(found) == 1:
        return found[0] != session_canon
    folded = _folded(heard)
    if folded in {"hvac", "plumbing", "electrical", "roofing", "pest"}:
        return folded != session_canon
    if folded == session_canon or folded == _folded(session_trade):
        return False
    return False


def _address_contradicts(session_street: str, proposed: str) -> bool:
    """Return whether the proposed address names a different street.

    Args:
        session_street: The collected street address.
        proposed: The model address. Empty does not contradict.

    Returns:
        True only when the proposal has a different house number or street name.
    """
    heard = str(proposed or "").strip()
    if not heard:
        return False
    session_key = _street_key(session_street)
    proposed_key = _street_key(heard)
    if not session_key or not proposed_key:
        return _folded(session_street) not in _folded(heard) and _folded(heard) not in _folded(session_street)
    return session_key != proposed_key


def _canonical_trade(value: str) -> str:
    """Return a canonical trade name.

    Args:
        value: A trade or job-type string.

    Returns:
        The canonical trade, or the folded text when no alias matches.
    """
    found = trade_from_text(value)
    if found:
        return found
    return _folded(value)


def _street_key(value: str) -> str:
    """Return a comparable street key without city, state, or ZIP.

    Args:
        value: A street address that may include city, state, ZIP, or punctuation.

    Returns:
        House number, street name, and suffix when those parts are present.
    """
    text = _ZIP.sub(" ", str(value or ""))
    text = _STATE.sub(" ", text)
    text = _PUNCT.sub(" ", text)
    tokens = [_SUFFIX.get(token, token) for token in _folded(text).split() if token]
    if not tokens:
        return ""
    kept: list[str] = []
    for token in tokens:
        kept.append(token)
        if token in _SUFFIX.values() and len(kept) >= 2:
            break
    return " ".join(kept)


def _folded(value: str) -> str:
    """Fold text for comparison.

    Args:
        value: Raw text.

    Returns:
        Lowercased text with collapsed whitespace.
    """
    return " ".join(str(value or "").casefold().split())


def _blocked(reason_code: str) -> AvailabilityFill:
    """Build a blocked availability fill.

    Args:
        reason_code: The stable reason code.

    Returns:
        A fill result that must not run the tool.
    """
    return AvailabilityFill(False, "", "", reason_code, OPERATOR_MESSAGES[reason_code])
