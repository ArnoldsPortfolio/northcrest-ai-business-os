"""Parse unspoken caller facts from the same model turn. Code still validates them."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from northcrest_sales.receptionist.choice import match_offered_slot
from northcrest_sales.receptionist.extract import trade_from_text, trades_from_text

_LOG = logging.getLogger("northcrest.receptionist.reported")

VISIT_VALUES = ("wants_visit", "refuses", "callback_only", "quote_only", "cancels", "none", "yes", "no", "refuse", "callback", "quote", "person")
KNOWN_TRADES = ("hvac", "plumbing", "electrical", "roofing", "pest")
_FACT_KEYS = (
    "name",
    "name_quote",
    "trade",
    "trade_quote",
    "visit",
    "visit_quote",
    "time",
    "time_quote",
    "street",
    "street_quote",
    "zip",
    "zip_quote",
    "problem",
    "problem_quote",
)
_FACTS_START = re.compile(r"(?i)\bFACTS\b")
_FIELD = re.compile(r"(?i)\b(" + "|".join(_FACT_KEYS) + r")\s*=\s*(.*?)(?=\s+\b(?:" + "|".join(_FACT_KEYS) + r")\s*=|$)")
_HOLD_PREFIXES = ("FACTS",)
_ZIP = re.compile(r"^\d{5}$")
_NOT_NAMES = {"a", "an", "the", "here", "calling", "fine", "good", "okay", "ok"}

FACTS_INSTRUCTION = (
    "Before any spoken reply, write one line that the caller must never hear: "
    "FACTS with any of name, trade, visit, time, street, zip, problem that the caller just said. "
    "For each field also write the matching quote field, such as name_quote, using the caller's exact words. "
    "visit is yes, no, refuse, callback, quote, or person. trade is hvac, plumbing, electrical, roofing, or pest. "
    "Leave out a field the caller did not say. Put that FACTS line first. Then speak. "
    "Do not say the word FACTS."
)

OPERATOR_MESSAGES: dict[str, str] = {
    "facts_missing": "The model facts line was missing and was ignored.",
    "facts_malformed": "The model facts line was malformed and was ignored.",
    "facts_accepted": "A reported caller fact matched the utterance and passed validation.",
    "facts_quote_missing": "A reported caller fact had no quote and was ignored.",
    "facts_quote_absent": "A reported caller fact quote was not in the caller turn and was ignored.",
    "facts_invalid": "A reported caller fact failed validation and was ignored.",
    "facts_stripped": "The unspoken facts line was removed from speech.",
}


@dataclass(frozen=True)
class ReportedField:
    """One model-reported field and the caller quote that supports it."""

    value: str
    quote: str


@dataclass(frozen=True)
class ReportedFacts:
    """Structured facts from one model turn. They are never spoken."""

    fields: dict[str, ReportedField] = field(default_factory=dict)
    valid: bool = False
    message: str = ""


@dataclass(frozen=True)
class AcceptedFacts:
    """Facts that code accepted after quote and value checks."""

    name: str = ""
    trade: str = ""
    visit: str = ""
    time_slot_id: str = ""
    street: str = ""
    zip_or_area: str = ""
    problem: str = ""
    phone: str = ""
    ask_time: bool = False
    message: str = ""
    quote_turns: dict[str, int] = field(default_factory=dict)


def split_spoken_and_facts(raw: str) -> tuple[str, ReportedFacts]:
    """Separate caller speech from the unspoken facts line.

    Args:
        raw: The full model text, which may include a FACTS line.

    Returns:
        The speakable text and the parsed facts. A missing or malformed line is invalid.
        Facts text is removed from speech even when the values are invalid.
    """
    text = str(raw or "")
    start = _facts_start(text)
    spoken = _spoken_without_facts(text, start)
    if start is None:
        return spoken, ReportedFacts({}, False, OPERATOR_MESSAGES["facts_missing"])
    parsed = _parse_fields(_facts_span(text, start))
    if not parsed:
        return spoken, ReportedFacts({}, False, OPERATOR_MESSAGES["facts_malformed"])
    return spoken, ReportedFacts(parsed, True, OPERATOR_MESSAGES["facts_accepted"])


def speakable_chunk(chunk: str, pending: str) -> tuple[str, str]:
    """Hold back facts text so it is never spoken.

    Args:
        chunk: The next streamed text piece.
        pending: Text held from earlier chunks.

    Returns:
        The text that may be spoken now, and the new pending buffer.
    """
    buf = f"{pending}{chunk or ''}"
    marker = _facts_start(buf)
    if marker is None:
        return _hold_partial_marker(buf)
    held = buf[marker:]
    newline = held.find("\n")
    if newline < 0:
        return buf[:marker], held
    spoken_after, still_held = speakable_chunk(held[newline + 1 :], "")
    return f"{buf[:marker]}{spoken_after}", still_held


def speech_contains_facts(text: str) -> bool:
    """Return whether caller-facing text still contains the facts marker.

    Args:
        text: Text that would be spoken.

    Returns:
        True when FACTS is present.
    """
    return bool(_FACTS_START.search(str(text or "")))


def facts_from_reply(fields: dict | None) -> ReportedFacts:
    """Turn a structured reply into the fact object code already validates.

    Args:
        fields: Parsed structured fields, or None.

    Returns:
        Reported facts. Empty or missing fields stay invalid.
    """
    if not fields:
        return ReportedFacts(message=OPERATOR_MESSAGES["facts_missing"])
    parsed: dict[str, ReportedField] = {}
    for name in ("name", "trade", "visit", "time", "street", "zip", "problem", "phone"):
        value = str(fields.get(name) or "").strip()
        quote = str(fields.get(f"{name}_quote") or "").strip()
        if value or quote:
            parsed[name] = ReportedField(value, quote)
    if not parsed:
        return ReportedFacts(message=OPERATOR_MESSAGES["facts_missing"])
    return ReportedFacts(parsed, True, OPERATOR_MESSAGES["facts_accepted"])


def accept_reported_facts(
    facts: ReportedFacts,
    caller_text: str,
    availability: dict | None = None,
    caller_turns: tuple[str, ...] | None = None,
    trade_weak: bool = False,
) -> AcceptedFacts:
    """Accept reported facts only when the quote is in a caller turn and the value is valid.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.
        availability: The last get_availability result, used to validate a chosen time.
        caller_turns: Every caller utterance on this call, oldest first. Agent speech is not included.
        trade_weak: True when the stored trade came only from a weak symptom cue.

    Returns:
        Accepted values. Invalid or unsupported fields stay empty. An ambiguous
        time sets ask_time so code can ask which offered time the caller meant.
        Each accepted field records the caller turn its quote came from.
    """
    turns = caller_turns or (caller_text,)
    if not facts.valid:
        _LOG.info("receptionist reported %s", facts.message or OPERATOR_MESSAGES["facts_missing"])
        return AcceptedFacts(message=facts.message or OPERATOR_MESSAGES["facts_missing"])
    accepted = {
        "name": _accept_name(facts, turns),
        "trade": _accept_trade(facts, turns, trade_weak),
        "visit": _accept_visit(facts, turns),
        "street": _accept_street(facts, turns),
        "zip_or_area": _accept_zip(facts, turns),
        "problem": _accept_problem(facts, turns),
        "phone": _accept_phone(facts, turns),
    }
    slot_id, ask_time = _accept_time(facts, turns, availability)
    result = AcceptedFacts(
        name=accepted["name"],
        trade=accepted["trade"],
        visit=accepted["visit"],
        time_slot_id=slot_id,
        street=accepted["street"],
        zip_or_area=accepted["zip_or_area"],
        problem=accepted["problem"],
        phone=accepted["phone"],
        ask_time=ask_time,
        message=OPERATOR_MESSAGES["facts_accepted"],
        quote_turns=_quote_turns(facts, turns),
    )
    _LOG.info("receptionist reported facts_accepted %s", OPERATOR_MESSAGES["facts_accepted"])
    return result


def _accept_name(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported name when the quote is in the turn and the name is usable.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        The accepted name, or an empty string.
    """
    field = _supported(facts, "name", caller_turns)
    if field is None:
        return ""
    parts = [part for part in field.value.split() if part]
    if not parts or len(parts) > 3:
        return _reject("name")
    if any(part.casefold() in _NOT_NAMES for part in parts):
        return _reject("name")
    if not all(_name_part(part) for part in parts):
        return _reject("name")
    if not all(part.casefold() in field.quote.casefold() for part in parts):
        return _reject("name")
    return " ".join(parts)


def _accept_unquoted_trade(value: str, caller_turns: tuple[str, ...], trade_weak: bool = False) -> str:
    """Accept a closed-enum trade when the caller words do not name a different trade.

    Args:
        value: The model trade.
        caller_turns: Caller utterances. Agent speech is not included.
        trade_weak: True when the stored trade came only from a weak symptom cue.

    Returns:
        The trade, or empty when the value is unknown or the caller named another trade.
        A weak cue does not count as the caller naming a trade.
    """
    trade = value.strip().lower()
    if trade not in KNOWN_TRADES:
        return _reject("trade")
    spoken = trades_from_text(" ".join(caller_turns))
    if spoken and trade not in spoken and not trade_weak:
        return _reject("trade")
    return trade


def _accept_trade(facts: ReportedFacts, caller_turns: tuple[str, ...], trade_weak: bool = False) -> str:
    """Accept a reported trade when it is a known trade supported by the quote.

    Args:
        facts: Parsed model facts.
        caller_turns: Caller utterances. Agent speech is not included.
        trade_weak: True when the stored trade came only from a weak symptom cue.

    Returns:
        The canonical trade, or an empty string.
    """
    field = facts.fields.get("trade")
    if field is not None and field.value and (not field.quote or _quote_turn(field.quote, caller_turns) < 0):
        return _accept_unquoted_trade(field.value, caller_turns, trade_weak)
    field = _supported(facts, "trade", caller_turns)
    if field is None:
        return ""
    value = field.value.strip().lower()
    if value not in KNOWN_TRADES:
        mapped = trade_from_text(field.value) or trade_from_text(field.quote)
        if mapped not in KNOWN_TRADES:
            return _reject("trade")
        value = mapped
    quoted = trades_from_text(field.quote)
    if quoted and value not in quoted and trade_from_text(field.quote) not in {"", value}:
        return _reject("trade")
    return value


def _accept_visit(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported visit intent when the quote is in the caller turn.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        yes, no, refuse, callback, quote, person, or an empty string.
    """
    field = _supported(facts, "visit", caller_turns)
    if field is None:
        return ""
    value = field.value.strip().lower()
    if value not in VISIT_VALUES:
        return _reject("visit")
    if value in {"quote_only", "quote"} and not _asks_for_quote(field.quote):
        return _reject("visit")
    if value in {"callback_only", "callback"} and _corrects_callback_number(field.quote):
        return _reject("visit")
    return value


def _accept_street(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported street when the quote is in the turn and looks like a street.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        The accepted street, or an empty string.
    """
    field = _supported(facts, "street", caller_turns)
    if field is None:
        return ""
    value = " ".join(field.value.replace('"', "").replace("'", "").split())
    if not re.search(r"\d{1,5}\s+\w+", value):
        return _reject("street")
    return value


def _accept_phone(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported callback number when the quote is in the caller turn.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        The digit string, or an empty string.
    """
    field = _supported(facts, "phone", caller_turns)
    if field is None:
        return ""
    digits = "".join(ch for ch in field.value if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return _reject("phone")
    quoted = "".join(ch for ch in field.quote if ch.isdigit())
    if digits not in quoted and quoted[-10:] != digits:
        return _reject("phone")
    return digits


def _name_part(part: str) -> bool:
    """Return whether one name part uses letters, an apostrophe, or a hyphen.

    Args:
        part: One word of a reported name.

    Returns:
        True when the part can be a name.
    """
    cleaned = part.replace("'", "").replace("-", "")
    return bool(cleaned) and cleaned.isalpha()


def _asks_for_quote(quote: str) -> bool:
    """Return whether the quoted words ask for a price rather than describe a problem.

    Args:
        quote: The caller's quoted words.

    Returns:
        True when the quote asks for a quote, estimate, or price.
    """
    low = quote.casefold()
    return any(word in low for word in ("quote", "estimate", "how much", "the price", "a price"))


def _corrects_callback_number(quote: str) -> bool:
    """Return whether the quote corrects a callback number instead of asking for a callback.

    Args:
        quote: The caller's quoted words.

    Returns:
        True when the caller is correcting the stored number.
    """
    low = quote.casefold()
    return "callback number" in low or "number is wrong" in low


def _accept_zip(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported ZIP when it is five digits and the quote is in the turn.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        The ZIP, or an empty string.
    """
    field = _supported(facts, "zip", caller_turns)
    caller_text = " ".join(caller_turns)
    if field is None:
        return ""
    digits = "".join(ch for ch in field.value if ch.isdigit())[:5]
    if not _ZIP.match(digits) or digits == "00000":
        return _reject("zip")
    if digits not in "".join(ch for ch in caller_text if ch.isdigit()) and digits not in field.quote:
        return _reject("zip")
    return digits


def _accept_problem(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> str:
    """Accept a reported problem when the quote is in the caller turn.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.

    Returns:
        The problem text, or an empty string.
    """
    field = _supported(facts, "problem", caller_turns)
    if field is None:
        return ""
    value = " ".join(field.value.split())
    if len(value) < 3:
        return _reject("problem")
    return value[:180]


def _accept_time(facts: ReportedFacts, caller_turns: tuple[str, ...], availability: dict | None) -> tuple[str, bool]:
    """Accept a reported time only when it matches exactly one offered slot.

    Args:
        facts: Parsed model facts.
        caller_text: The latest caller utterance.
        availability: The last get_availability result.

    Returns:
        The slot id and whether code should ask which offered time was meant.
    """
    field = _supported(facts, "time", caller_turns)
    if field is None:
        return "", False
    choice = match_offered_slot(field.value, availability)
    if choice.status == "slot_matched":
        return choice.slot_id, False
    quoted = match_offered_slot(field.quote, availability)
    if quoted.status == "slot_matched":
        return quoted.slot_id, False
    if choice.status == "slot_ambiguous" or quoted.status == "slot_ambiguous":
        _LOG.info("receptionist reported slot_ambiguous %s", "More than one offered time fits what the caller said.")
        return "", True
    return _reject("time"), False


def _supported(facts: ReportedFacts, name: str, caller_turns: tuple[str, ...]) -> ReportedField | None:
    """Return a field only when its quote is present in a caller turn.

    Args:
        facts: Parsed model facts.
        name: Field name without the quote suffix.
        caller_turns: Caller utterances on this call. Agent speech is not included.

    Returns:
        The field, or None when it is missing or unsupported.
    """
    field = facts.fields.get(name)
    if field is None or not field.value:
        return None
    if not field.quote:
        _LOG.info("receptionist reported facts_quote_missing %s", OPERATOR_MESSAGES["facts_quote_missing"])
        return None
    if _quote_turn(field.quote, caller_turns) < 0:
        _LOG.info("receptionist reported facts_quote_absent %s", OPERATOR_MESSAGES["facts_quote_absent"])
        return None
    return field


def _quote_turns(facts: ReportedFacts, caller_turns: tuple[str, ...]) -> dict[str, int]:
    """Record which caller turn supports each reported quote.

    Args:
        facts: Parsed model facts.
        caller_turns: Caller utterances, oldest first.

    Returns:
        Field name to turn index. Missing quotes are omitted.
    """
    found: dict[str, int] = {}
    for name, item in facts.fields.items():
        index = _quote_turn(item.quote, caller_turns)
        if index >= 0:
            found[name] = index
    return found


def _quote_turn(quote: str, caller_turns: tuple[str, ...]) -> int:
    """Return the latest caller turn that contains the quote.

    Args:
        quote: The model's evidence quote.
        caller_turns: Caller utterances, oldest first.

    Returns:
        The turn index, or -1 when no caller turn contains the quote.
    """
    for index in range(len(caller_turns) - 1, -1, -1):
        if _quote_in_turn(quote, caller_turns[index]):
            return index
    return -1


def _quote_in_turn(quote: str, caller_text: str) -> bool:
    """Return whether the quote appears in the caller turn.

    Args:
        quote: The model's evidence quote.
        caller_text: The latest caller utterance.

    Returns:
        True when the folded quote is contained in the folded caller text.
    """
    needle = _folded(quote)
    haystack = _folded(caller_text)
    return bool(needle) and needle in haystack


def _parse_fields(span: str) -> dict[str, ReportedField]:
    """Read fact values and quotes from a FACTS line.

    Args:
        span: The facts line.

    Returns:
        Fields keyed by name. Quote fields are attached to the matching value.
    """
    raw: dict[str, str] = {}
    for match in _FIELD.finditer(span):
        raw[match.group(1).lower()] = match.group(2).strip(" ,;|")
    fields: dict[str, ReportedField] = {}
    for key in ("name", "trade", "visit", "time", "street", "zip", "problem"):
        value = raw.get(key, "").strip()
        quote = raw.get(f"{key}_quote", "").strip()
        if value or quote:
            fields[key] = ReportedField(value, quote)
    return fields


def _facts_start(text: str) -> int | None:
    """Find the start of a FACTS line.

    Args:
        text: Raw or buffered model text.

    Returns:
        The index of the marker, or None.
    """
    found = _FACTS_START.search(text)
    if found is None:
        return None
    return found.start()


def _facts_span(text: str, start: int) -> str:
    """Return the facts line only.

    Args:
        text: Raw model text.
        start: Facts start index.

    Returns:
        The facts line.
    """
    after = text[start:]
    newline = after.find("\n")
    if newline >= 0:
        return after[:newline]
    return after


def _spoken_without_facts(text: str, start: int | None) -> str:
    """Remove the facts span and keep the surrounding speech.

    Args:
        text: Raw model text.
        start: Facts start index, or None.

    Returns:
        Speakable text with the facts line removed.
    """
    if start is None:
        return " ".join(part.strip() for part in text.splitlines() if part.strip())
    before = text[:start]
    after = text[start:]
    newline = after.find("\n")
    rest = after[newline + 1 :] if newline >= 0 else ""
    kept = f"{before} {rest}".strip()
    _LOG.info("receptionist reported facts_stripped %s", OPERATOR_MESSAGES["facts_stripped"])
    return " ".join(part.strip() for part in kept.splitlines() if part.strip())


def _hold_partial_marker(text: str) -> tuple[str, str]:
    """Keep a trailing prefix of FACTS out of speech.

    Args:
        text: Buffered stream text with no complete facts marker.

    Returns:
        Speakable text and a held suffix that might become the marker.
    """
    upper = text.upper()
    hold = 0
    for prefix in _HOLD_PREFIXES:
        for size in range(min(len(prefix), len(upper)), 0, -1):
            if prefix.startswith(upper[-size:]):
                hold = max(hold, size)
                break
    if hold:
        return text[:-hold], text[-hold:]
    return text, ""


def _folded(value: str) -> str:
    """Fold text for a quote comparison.

    Args:
        value: Raw text.

    Returns:
        Lowercased text with punctuation turned into spaces.
    """
    kept = [char.lower() if char.isalnum() or char.isspace() else " " for char in str(value or "")]
    return " ".join("".join(kept).split())


def _reject(name: str) -> str:
    """Log a rejected fact and return an empty value.

    Args:
        name: The field name.

    Returns:
        An empty string.
    """
    _LOG.info("receptionist reported facts_invalid %s %s", name, OPERATOR_MESSAGES["facts_invalid"])
    return ""
