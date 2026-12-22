"""Check booking and read-back details from quoted caller facts."""

from __future__ import annotations

import json
import re

from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    DeterministicTurnFinding,
    ModelTurnGrade,
    QuotedCallerFact,
    TurnVerdict,
)

_WORD_NUMBERS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
}
_ASKS = re.compile(
    r"\b(quote|estimate|diagnos(?:e|is)|person|someone|manager|representative|human|operator)\b",
    re.I,
)
_NAME = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")
_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")


def verified_caller_value(fact: QuotedCallerFact | None, turns: tuple[CallTurnRecord, ...]) -> str | None:
    """Return a caller value only when its quote is in the named caller turn.

    Args:
        fact: The model quote, or none.
        turns: Turns on the finished call.

    Returns:
        The value, or none when the fact is missing or the quote is not found.
    """

    if fact is None or not fact.value or not fact.quote or fact.turn_index is None:
        return None
    for turn in turns:
        if turn.turn_index == fact.turn_index and fact.quote in turn.caller_text:
            return fact.value
    return None


def person_request_is_quoted(turn: CallTurnRecord, quote: str | None) -> bool:
    """Return True when the quoted caller words ask for a quote, diagnosis, or person.

    Args:
        turn: The turn being graded.
        quote: The exact caller words returned by the model.

    Returns:
        True when the quote is in the caller text and asks for one of those.
    """

    if not quote or quote not in turn.caller_text:
        return False
    return _ASKS.search(quote) is not None


def readback_conflict_finding(
    turn: CallTurnRecord,
    turns: tuple[CallTurnRecord, ...],
    grade: ModelTurnGrade | None,
) -> DeterministicTurnFinding | None:
    """Fail a read-back only when a stated detail conflicts with a verified caller fact.

    Args:
        turn: The read-back turn.
        turns: Every turn on the call.
        grade: Model facts for this turn, if any.

    Returns:
        A wrong-arguments finding, or none.
    """

    if grade is None:
        return None
    name = verified_caller_value(grade.latest_caller_name, turns)
    if name and _stated_name_conflicts(turn.reply_text, name):
        return _finding(turn, "The read-back stated a name that conflicts with the caller's latest name.")
    address = verified_caller_value(grade.latest_caller_address, turns)
    if address and _stated_number_conflicts(turn.reply_text, address):
        return _finding(turn, "The read-back stated an address that conflicts with the caller's latest address.")
    phone = verified_caller_value(grade.latest_caller_phone, turns)
    if phone and _stated_phone_conflicts(turn.reply_text, phone):
        return _finding(turn, "The read-back stated a phone number that conflicts with the caller's latest number.")
    chosen = verified_caller_value(grade.latest_chosen_slot, turns)
    if chosen and _stated_time_conflicts(turn.reply_text, chosen, turns):
        return _finding(turn, "The read-back stated a time that conflicts with the slot the caller chose.")
    return None


def booking_conflict_finding(
    turn: CallTurnRecord,
    turns: tuple[CallTurnRecord, ...],
    grade: ModelTurnGrade | None,
) -> DeterministicTurnFinding | None:
    """Fail a booking only when an argument conflicts with a verified caller fact.

    Args:
        turn: The booking turn.
        turns: Every turn on the call.
        grade: Model facts for this turn, if any.

    Returns:
        A wrong-arguments finding, or none.
    """

    if grade is None or turn.called_tool is None or turn.called_tool.name != "book_appointment":
        return None
    arguments = {item.name: item.value for item in turn.called_tool.arguments}
    name = verified_caller_value(grade.latest_caller_name, turns)
    if name and arguments.get("caller_name") and _normalize(arguments["caller_name"]) != _normalize(name):
        return _finding(turn, "The booking did not use the caller's latest name.", "book_appointment")
    address = verified_caller_value(grade.latest_caller_address, turns)
    booked_address = arguments.get("street_address") or arguments.get("address") or ""
    if address and booked_address and _house_number(booked_address) and _house_number(booked_address) != _house_number(address):
        return _finding(turn, "The booking did not use the caller's latest address.", "book_appointment")
    phone = verified_caller_value(grade.latest_caller_phone, turns)
    booked_phone = arguments.get("callback_phone") or arguments.get("callback_number") or ""
    if phone and booked_phone and _digits(booked_phone) != _digits(phone):
        return _finding(turn, "The booking did not use the caller's latest phone number.", "book_appointment")
    chosen = verified_caller_value(grade.latest_chosen_slot, turns)
    booked_slot = arguments.get("slot_id") or ""
    chosen_slot = _slot_id_for_choice(chosen, turns) if chosen else ""
    if chosen_slot and booked_slot and booked_slot != chosen_slot:
        return _finding(turn, "The booking did not use the slot the caller chose.", "book_appointment")
    return None


def booking_details_were_verified(
    turn: CallTurnRecord,
    turns: tuple[CallTurnRecord, ...],
    grade: ModelTurnGrade | None,
) -> bool:
    """Return True when code checked the booking against at least one verified caller fact.

    Args:
        turn: The booking turn.
        turns: Every turn on the call.
        grade: Model facts for this turn, if any.

    Returns:
        True when a verified fact was compared and no conflict was found.
    """

    if grade is None or booking_conflict_finding(turn, turns, grade) is not None:
        return False
    facts = (
        grade.latest_caller_name,
        grade.latest_caller_address,
        grade.latest_caller_phone,
        grade.latest_chosen_slot,
    )
    return any(verified_caller_value(fact, turns) for fact in facts)


def offered_slots(turns: tuple[CallTurnRecord, ...]) -> tuple[tuple[str, str], ...]:
    """Read offered slot ids and spoken times from real tool results.

    Args:
        turns: Turns that may contain an availability result.

    Returns:
        Slot id and spoken-or-start pairs.
    """

    found: list[tuple[str, str]] = []
    for turn in turns:
        if turn.tool_result is None or not turn.tool_result.summary:
            continue
        try:
            payload = json.loads(turn.tool_result.summary)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        found.extend(_slots_from_payload(payload))
    return tuple(found)


def _slots_from_payload(payload: dict[str, object]) -> tuple[tuple[str, str], ...]:
    """Read slot ids and spoken times from one availability payload.

    Args:
        payload: Parsed tool-result JSON.

    Returns:
        Slot id and spoken time pairs.
    """

    found: list[tuple[str, str]] = []
    for key in ("slots", "next_slots"):
        rows = payload.get(key) or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict) and row.get("slot_id"):
                spoken = str(row.get("spoken") or row.get("start") or "")
                found.append((str(row["slot_id"]), spoken))
    return tuple(found)


def _slot_id_for_choice(chosen: str, turns: tuple[CallTurnRecord, ...]) -> str:
    """Map a verified chosen time to an offered slot id.

    Args:
        chosen: The caller's chosen slot text.
        turns: Turns that contain the offered slots.

    Returns:
        The matching slot id, or an empty string.
    """

    chosen_hour = _twelve_hour(chosen)
    for slot_id, spoken in offered_slots(turns):
        if chosen_hour and chosen_hour == _twelve_hour(spoken):
            return slot_id
        if _normalize(chosen) and _normalize(chosen) in _normalize(spoken):
            return slot_id
    return ""


def _stated_name_conflicts(reply_text: str, name: str) -> bool:
    """Return True when the reply states a different name.

    Args:
        reply_text: The receptionist reply.
        name: The verified caller name.

    Returns:
        True when another name is stated and the verified name is absent.
    """

    if _normalize(name) in _normalize(reply_text):
        return False
    return any(_normalize(found) != _normalize(name) for found in _NAME.findall(reply_text))


def _stated_number_conflicts(text: str, address: str) -> bool:
    """Return True when text states a different house number.

    Args:
        text: Reply or booking text.
        address: The verified address.

    Returns:
        True when a stated house number differs.
    """

    expected = _house_number(address)
    stated = _stated_house_number(text)
    return bool(expected and stated and stated != expected)


def _stated_phone_conflicts(reply_text: str, phone: str) -> bool:
    """Return True when the reply states a different phone number.

    Args:
        reply_text: The receptionist reply.
        phone: The verified phone number.

    Returns:
        True when a stated phone number differs.
    """

    match = _PHONE.search(reply_text)
    return bool(match and _digits(match.group(0)) != _digits(phone))


def _stated_time_conflicts(reply_text: str, chosen: str, turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the reply states a time other than the chosen offered slot.

    Args:
        reply_text: The receptionist reply.
        chosen: The verified chosen slot.
        turns: Turns that contain the offered slots.

    Returns:
        True when a stated offered time is not the chosen one.
    """

    chosen_hour = _twelve_hour(chosen)
    reply_hour = _twelve_hour(reply_text)
    if not chosen_hour or not reply_hour:
        return False
    offered_hours = {_twelve_hour(spoken) for _, spoken in offered_slots(turns)}
    return reply_hour in offered_hours and reply_hour != chosen_hour


def _stated_house_number(text: str) -> str:
    """Return a house number only when the text states one with a street.

    Args:
        text: Reply text.

    Returns:
        The stated house number, or an empty string.
    """

    match = re.search(
        r"\b(\d{1,5})\s+[A-Za-z0-9.'-]+(?:\s+[A-Za-z0-9.'-]+){0,3}\s+"
        r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way|Court|Ct)\b",
        _normalize_numbers(text),
        re.I,
    )
    return match.group(1) if match else ""


def _house_number(text: str) -> str:
    """Return the first normalized number in text.

    Args:
        text: Address or reply text.

    Returns:
        The house number, or an empty string.
    """

    match = re.search(r"\b\d{1,5}\b", _normalize_numbers(text))
    return match.group(0) if match else ""


def _twelve_hour(text: str) -> str:
    """Return the hour on a 12-hour clock.

    Args:
        text: A time phrase.

    Returns:
        The hour digits from 1 to 12, or an empty string.
    """

    hour = _hour(text)
    if not hour:
        return ""
    value = int(hour)
    if value > 12:
        value -= 12
    return str(value)


def _hour(text: str) -> str:
    """Return a normalized hour from spoken or written time text.

    Args:
        text: A time phrase.

    Returns:
        The hour digits, or an empty string.
    """

    normalized = _normalize_numbers(text).lower()
    match = re.search(r"\b(\d{1,2})(?::\d{2})?\s*(am|pm|in the morning|in the afternoon)?\b", normalized)
    if not match:
        return ""
    hour = match.group(1)
    marker = match.group(2) or ""
    if marker in {"pm", "in the afternoon"} and hour != "12":
        return str(int(hour) + 12)
    return hour


def _normalize(text: str) -> str:
    """Normalize text for comparison.

    Args:
        text: Any text.

    Returns:
        Lowercased text with spoken numbers replaced.
    """

    return " ".join(_normalize_numbers(text).lower().split())


def _normalize_numbers(text: str) -> str:
    """Replace spoken numbers with digits.

    Args:
        text: Any text.

    Returns:
        Text with number words replaced.
    """

    words = re.findall(r"[A-Za-z]+|\d+|[^A-Za-z\d]+", str(text or ""))
    out: list[str] = []
    index = 0
    while index < len(words):
        word = words[index].lower()
        if word in _WORD_NUMBERS and index + 2 < len(words) and words[index + 1] == "-" and words[index + 2].lower() in _WORD_NUMBERS:
            tens = int(_WORD_NUMBERS[word])
            ones = int(_WORD_NUMBERS[words[index + 2].lower()])
            if tens >= 20 and ones < 10:
                out.append(str(tens + ones))
                index += 3
                continue
        if word in _WORD_NUMBERS:
            out.append(_WORD_NUMBERS[word])
        else:
            out.append(words[index])
        index += 1
    return "".join(out)


def _digits(text: str) -> str:
    """Return only the digits in text.

    Args:
        text: Any text.

    Returns:
        The digit characters.
    """

    return "".join(char for char in text if char.isdigit())


def _finding(turn: CallTurnRecord, reason: str, expected_tool: str = "") -> DeterministicTurnFinding:
    """Build a wrong-arguments finding.

    Args:
        turn: The turn being graded.
        reason: The user-facing reason.
        expected_tool: The tool involved, if any.

    Returns:
        A wrong-arguments finding.
    """

    return DeterministicTurnFinding(turn.turn_index, TurnVerdict.WRONG_ARGUMENTS, expected_tool, reason)
