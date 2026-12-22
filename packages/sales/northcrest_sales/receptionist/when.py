"""Read a date the caller named. Code owns the lookup date."""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta

_LOG = logging.getLogger("northcrest.receptionist.when")

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DAY = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)

OPERATOR_MESSAGES = {
    "date_named": "The caller named a day, so the lookup uses that date.",
    "date_soonest": "The caller named no day, so the lookup uses the soonest openings.",
}


def preferred_date(turns: tuple[str, ...] | list[str], *, today: date | None = None) -> str:
    """Return the earliest lookup date from the caller's own words.

    Args:
        turns: Caller utterances on this call, oldest first.
        today: The day used to resolve a weekday. Defaults to the current date.

    Returns:
        An ISO date when the caller named a day. Empty when no day was named,
        so the lookup can ask for the soonest openings.
    """
    day = today or date.today()
    named = ""
    for turn in turns:
        found = _date_in_turn(str(turn or ""), day)
        if found:
            named = found
    if named:
        _LOG.info("receptionist when date_named %s", OPERATOR_MESSAGES["date_named"])
        return named
    _LOG.info("receptionist when date_soonest %s", OPERATOR_MESSAGES["date_soonest"])
    return ""


def _date_in_turn(text: str, today: date) -> str:
    """Return one ISO date named in a caller turn.

    Args:
        text: One caller utterance.
        today: The day used to resolve a weekday.

    Returns:
        An ISO date, or empty when this turn named no day.
    """
    iso = _ISO.search(text)
    if iso:
        return iso.group(1)
    match = _DAY.search(text)
    if match is None:
        return ""
    target = _DAYS.index(match.group(1).lower())
    delta = (target - today.weekday()) % 7
    return (today + timedelta(days=delta)).isoformat()
