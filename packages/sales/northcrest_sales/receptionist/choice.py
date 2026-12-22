"""Match a caller time choice to a slot offered on this call."""

from __future__ import annotations

import re
from dataclasses import dataclass

OPERATOR_MESSAGES: dict[str, str] = {
    "slot_matched": "The caller chose a time that was offered on this call.",
    "slot_unmatched": "The caller did not choose one of the times offered on this call.",
    "slot_ambiguous": "More than one offered time fits what the caller said.",
    "no_offer": "No times have been offered on this call yet.",
}

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_HOUR_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b", re.I)
_SPOKEN = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b.*?\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b",
    re.I,
)


@dataclass(frozen=True)
class SlotChoice:
    """One attempt to match a caller time to an offered slot.

    Attributes:
        slot_id: The chosen slot, or empty when none or more than one fits.
        status: slot_matched, slot_unmatched, slot_ambiguous, or no_offer.
        message: Operator message. Not spoken to the caller.
    """

    slot_id: str
    status: str
    message: str


def offered_slot_id(heard: str, availability: dict | None) -> str:
    """Return the offered slot id the caller named, or an empty string.

    Args:
        heard: The latest caller utterance.
        availability: The last get_availability result on this call.

    Returns:
        The matching slot_id when exactly one offered time is named. Empty when
        nothing was offered, nothing matched, or more than one offered time matched.
    """
    return match_offered_slot(heard, availability).slot_id


def match_offered_slot(heard: str, availability: dict | None) -> SlotChoice:
    """Match a caller time choice to the slots offered on this call.

    Args:
        heard: The latest caller utterance or a reported time value.
        availability: The last get_availability result on this call.

    Returns:
        The unique matching slot, or an empty choice when none or several fit.
    """
    slots = list((availability or {}).get("slots") or [])[:2]
    if not slots:
        return SlotChoice("", "no_offer", OPERATOR_MESSAGES["no_offer"])
    text = str(heard or "").strip().lower()
    if not text:
        return SlotChoice("", "slot_unmatched", OPERATOR_MESSAGES["slot_unmatched"])
    matched = [slot for slot in slots if _names_slot(text, slot)]
    if len(matched) == 1:
        return SlotChoice(str(matched[0].get("slot_id") or ""), "slot_matched", OPERATOR_MESSAGES["slot_matched"])
    constrained = [slot for slot in slots if _fits_constraints(text, slot, slots)]
    if len(constrained) == 1:
        return SlotChoice(str(constrained[0].get("slot_id") or ""), "slot_matched", OPERATOR_MESSAGES["slot_matched"])
    if len(matched) > 1 or len(constrained) > 1:
        return SlotChoice("", "slot_ambiguous", OPERATOR_MESSAGES["slot_ambiguous"])
    return SlotChoice("", "slot_unmatched", OPERATOR_MESSAGES["slot_unmatched"])


def _names_slot(heard: str, slot: dict) -> bool:
    """Return whether the utterance names this offered slot.

    Args:
        heard: Lowercased caller utterance.
        slot: One offered slot with slot_id and spoken time.

    Returns:
        True when the slot id or the spoken time appears in the utterance.
    """
    slot_id = str(slot.get("slot_id") or "").strip().lower()
    spoken = str(slot.get("spoken") or "").strip().lower()
    if slot_id and slot_id in heard:
        return True
    return bool(spoken) and spoken in heard


def _fits_constraints(heard: str, slot: dict, offered: list[dict]) -> bool:
    """Return whether every stated time constraint fits this offered slot.

    Args:
        heard: Lowercased caller utterance.
        slot: One offered slot.
        offered: The slots offered on this call.

    Returns:
        True when the slot agrees with every weekday, hour, and day-part named.
        False when the utterance names no usable constraint.
    """
    parsed = _parse_spoken(slot)
    if parsed is None:
        return False
    day, hour, minute, period = parsed
    constraints = _constraints(heard, offered)
    if not constraints:
        return False
    return _constraints_fit(constraints, day, hour, minute, period, offered, slot)


def _constraints(heard: str, offered: list[dict]) -> dict[str, object]:
    """Read weekday, hour, and day-part constraints from the utterance.

    Args:
        heard: Lowercased caller utterance.
        offered: The slots offered on this call.

    Returns:
        Named constraints. Empty when the utterance does not choose a time.
    """
    found: dict[str, object] = {}
    for day in _DAYS:
        if re.search(rf"\b{day}\b", heard):
            found["day"] = day
            break
    hour, period = _heard_hour(heard)
    if hour is not None:
        found["hour"] = hour
    if period:
        found["period"] = period
    day_part = _day_part(heard)
    if day_part:
        found["day_part"] = day_part
    if re.search(r"\b(later|latest|second)\b", heard) and len(offered) == 2:
        found["later"] = True
    if re.search(r"\b(earlier|earliest|first)\b", heard) and len(offered) == 2:
        found["earlier"] = True
    return found


def _constraints_fit(
    constraints: dict[str, object],
    day: str,
    hour: int,
    minute: int,
    period: str,
    offered: list[dict],
    slot: dict,
) -> bool:
    """Return whether one offered slot satisfies the named constraints.

    Args:
        constraints: Weekday, hour, period, day-part, or earlier/later flags.
        day: Slot weekday.
        hour: Slot hour on a 12-hour clock.
        minute: Slot minute.
        period: Slot am or pm.
        offered: The slots offered on this call.
        slot: The slot being checked.

    Returns:
        True when every named constraint fits.
    """
    if constraints.get("day") and constraints["day"] != day:
        return False
    if constraints.get("hour") is not None and int(constraints["hour"]) != hour:
        return False
    if constraints.get("period") and constraints["period"] != period:
        return False
    if constraints.get("day_part") and not _day_part_fits(str(constraints["day_part"]), hour, period):
        return False
    if constraints.get("later") and not _is_later(slot, offered):
        return False
    if constraints.get("earlier") and not _is_earlier(slot, offered):
        return False
    return minute >= 0


def _parse_spoken(slot: dict) -> tuple[str, int, int, str] | None:
    """Read weekday, hour, minute, and period from an offered spoken time.

    Args:
        slot: One offered slot.

    Returns:
        The parsed parts, or None when the spoken time cannot be read.
    """
    spoken = str(slot.get("spoken") or "")
    found = _SPOKEN.search(spoken)
    if found is None:
        return None
    minute = int(found.group(3) or 0)
    return found.group(1).lower(), int(found.group(2)), minute, found.group(4).lower()


def _heard_hour(heard: str) -> tuple[int | None, str]:
    """Read an hour and optional am/pm from the utterance.

    Args:
        heard: Lowercased caller utterance.

    Returns:
        The hour on a 12-hour clock, and am, pm, or empty.
    """
    clock = _CLOCK.search(heard)
    if clock and clock.group(1):
        period = (clock.group(3) or "").replace(".", "").lower()
        return int(clock.group(1)), period
    for word, hour in _HOUR_WORDS.items():
        if re.search(rf"\b{word}\b", heard):
            period = "pm" if re.search(r"\b(afternoon|evening|pm|p\.m\.)\b", heard) else ""
            if re.search(r"\b(morning|am|a\.m\.)\b", heard):
                period = "am"
            return hour, period
    return None, ""


def _day_part(heard: str) -> str:
    """Read a day-part such as morning or early afternoon.

    Args:
        heard: Lowercased caller utterance.

    Returns:
        The day-part name, or an empty string.
    """
    if re.search(r"\b(after lunch|lunchtime|early afternoon)\b", heard):
        return "early_afternoon"
    if re.search(r"\blate morning\b", heard):
        return "late_morning"
    if re.search(r"\bafternoon\b", heard):
        return "afternoon"
    if re.search(r"\bmorning\b", heard):
        return "morning"
    if re.search(r"\bevening\b", heard):
        return "evening"
    return ""


def _day_part_fits(day_part: str, hour: int, period: str) -> bool:
    """Return whether a slot hour falls in the named day-part.

    Args:
        day_part: morning, late_morning, afternoon, early_afternoon, or evening.
        hour: Slot hour on a 12-hour clock.
        period: Slot am or pm.

    Returns:
        True when the slot belongs to that day-part.
    """
    if day_part == "morning":
        return period == "am"
    if day_part == "late_morning":
        return period == "am" and hour >= 10
    if day_part == "afternoon":
        return period == "pm" and hour != 12 or (period == "pm" and hour == 12)
    if day_part == "early_afternoon":
        return period == "pm" and hour in {12, 1, 2, 3}
    if day_part == "evening":
        return period == "pm" and hour >= 5
    return False


def _is_later(slot: dict, offered: list[dict]) -> bool:
    """Return whether this slot is the later of two offered times.

    Args:
        slot: The slot being checked.
        offered: The slots offered on this call.

    Returns:
        True when this slot is the later offered time.
    """
    ranked = _ranked(offered)
    return bool(ranked) and str(slot.get("slot_id") or "") == ranked[-1]


def _is_earlier(slot: dict, offered: list[dict]) -> bool:
    """Return whether this slot is the earlier of two offered times.

    Args:
        slot: The slot being checked.
        offered: The slots offered on this call.

    Returns:
        True when this slot is the earlier offered time.
    """
    ranked = _ranked(offered)
    return bool(ranked) and str(slot.get("slot_id") or "") == ranked[0]


def _ranked(offered: list[dict]) -> list[str]:
    """Order offered slot ids from earlier to later.

    Args:
        offered: The slots offered on this call.

    Returns:
        Slot ids sorted by weekday and clock time. Empty when a time cannot be read.
    """
    rows: list[tuple[int, int, int, str]] = []
    for slot in offered:
        parsed = _parse_spoken(slot)
        if parsed is None:
            return []
        day, hour, minute, period = parsed
        hour24 = hour % 12 + (12 if period == "pm" else 0)
        rows.append((_DAYS.index(day), hour24, minute, str(slot.get("slot_id") or "")))
    rows.sort()
    return [row[3] for row in rows]
