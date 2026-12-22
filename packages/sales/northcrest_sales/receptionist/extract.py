"""Pull obvious slots out of caller speech. Code owns the fields."""

from __future__ import annotations

import re

_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
_ZIP = re.compile(r"\b\d{5}\b")
_NAME = re.compile(
    r"\b(?:my name is|my name's|this is|i(?:'m| am)|it(?:'s| is)|sure,)\s+([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*)?)",
    re.I,
)
_ADDRESS = re.compile(
    r"\b\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s+(?:Street|St|Avenue|Ave|Road|Rd|Court|Ct|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way)\b",
    re.I,
)
_CORRECTION = re.compile(r"\b(no|not|actually|correction|i meant|callback is|the number is)\b", re.I)
_NOT_NAMES = {
    "a",
    "an",
    "the",
    "at",
    "in",
    "on",
    "to",
    "for",
    "ridiculous",
    "sorry",
    "calling",
    "here",
    "fine",
    "good",
    "okay",
    "ok",
    "just",
    "still",
    "not",
    "having",
    "looking",
}
_TRADE = (
    ("hvac", ("ac", "a/c", "air conditioning", "air conditioner", "air-conditioner", "cools the air", "furnace", "heat pump", "hvac", "ice cold")),
    ("plumbing", ("plumb", "leak", "drain", "water heater", "pipe", "sink", "faucet", "toilet", "garbage disposal")),
    ("electrical", ("electric", "outlet", "breaker", "spark", "wiring", "ceiling light")),
    ("roofing", ("roof", "shingle")),
    ("pest", ("pest", "termite", "rodent", "roach")),
)
# A symptom can point at a trade without the caller naming that trade.
_WEAK_TRADE_CUES = frozenset({"ice cold"})
_OTHER_ZIP = re.compile(
    r"\b(?:neighbor|neighbour|landlord|other house|their house|someone else|not my)\b",
    re.I,
)


def slots_from_speech(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    phone = _PHONE.search(text)
    if phone:
        found["callback_phone"] = "".join(ch for ch in phone.group(0) if ch.isdigit())
    zip_code = _ZIP.search(text)
    if zip_code:
        found["zip_or_area"] = zip_code.group(0)
    name = _introduced_name(text)
    if name:
        found["caller_name"] = name
    address = _ADDRESS.search(text)
    if address:
        found["street_address"] = address.group(0)
    trade = trade_from_text(text)
    if trade:
        found["trade"] = trade
        found["problem_summary"] = text.strip()[:180]
    return found


def trade_from_text(text: str) -> str:
    """Return the trade named in caller speech.

    Args:
        text: Caller speech or a proposed job type.

    Returns:
        A canonical trade when exactly one trade is named. Empty when none is
        recognized or when more than one trade is named.
    """
    found = trades_from_text(text)
    if len(found) == 1:
        return found[0]
    return ""


def trades_from_text(text: str) -> tuple[str, ...]:
    """Return every trade named in caller speech.

    Args:
        text: Caller speech or a proposed job type.

    Returns:
        Canonical trades in the configured order. Empty when none match.
        A plural trade word still counts as that trade.
    """
    low = str(text or "").lower()
    found: list[str] = []
    for trade, words in _TRADE:
        if any(_trade_word_hit(low, word) for word in words):
            found.append(trade)
    return tuple(found)


def trade_cue_is_weak(text: str) -> bool:
    """Return whether the trade guess came only from a weak symptom cue.

    Args:
        text: Caller speech from this call.

    Returns:
        True when every matched trade cue is weak. A named trade word is not weak.
    """
    hits = _trade_cue_hits(text)
    return bool(hits) and all(word in _WEAK_TRADE_CUES for word in hits)


def _trade_cue_hits(text: str) -> tuple[str, ...]:
    """Return the trade cue words present in caller speech.

    Args:
        text: Caller speech.

    Returns:
        The matched cue words, in the configured order.
    """
    low = str(text or "").lower()
    hits: list[str] = []
    for _trade, words in _TRADE:
        hits.extend(word for word in words if _trade_word_hit(low, word))
    return tuple(hits)


def zip_update(slots, text: str) -> str:
    """Decide how a newly stated ZIP should update the call.

    Args:
        slots: The current caller slots.
        text: The latest caller utterance.

    Returns:
        replace when a new valid ZIP should replace the old one, ask when the
        utterance is unclear, ignore when the ZIP belongs to someone else, and
        none when no new ZIP was stated.
    """
    found = [match.group(0) for match in _ZIP.finditer(str(text or ""))]
    usable = [item for item in found if item != "00000"]
    if not usable:
        return "none"
    if _OTHER_ZIP.search(text or ""):
        return "ignore"
    unique = tuple(dict.fromkeys(usable))
    if len(unique) > 1:
        return "ask"
    current = slots.get("zip_or_area") if hasattr(slots, "get") else ""
    if current and current != unique[0]:
        return "replace"
    return "none"


def apply_speech(slots, text: str) -> None:
    """Fill empty slots. A new caller ZIP replaces the old one unless it is unclear."""
    found = slots_from_speech(text)
    action = zip_update(slots, text)
    if action == "replace" and found.get("zip_or_area"):
        slots.correct("zip_or_area", found["zip_or_area"])
        found.pop("zip_or_area", None)
    if action in {"ask", "ignore"}:
        found.pop("zip_or_area", None)
    if _CORRECTION.search(text) or _street_changed(slots, found):
        _apply_correction(slots, found)
        return
    slots.apply(found)


def _apply_correction(slots, found: dict[str, str]) -> None:
    for name, value in found.items():
        if slots.filled(name) and slots.get(name) != value:
            slots.correct(name, value)
            continue
        slots.apply({name: value})


def _introduced_name(text: str) -> str:
    """Read a name only when the caller is introducing themselves.

    Args:
        text: The latest caller utterance.

    Returns:
        The introduced name, or an empty string. A bare pair of words is not a name.
    """
    named = _caller_name(text)
    if named:
        return named
    heard = text or ""
    identified = bool(_PHONE.search(heard) or _ADDRESS.search(heard))
    match = re.search(r"\b([A-Z][A-Za-z'-]+)\s+([A-Z][A-Za-z'-]+)(?:\s+here)?\b", heard)
    if match is None or (not identified and "here" not in heard.lower()):
        return ""
    parts = [match.group(1), match.group(2)]
    blocked = _NOT_NAMES | {"street", "avenue", "road", "drive", "lane", "court", "boulevard", "way"}
    if any(part.casefold() in blocked for part in parts):
        return ""
    return " ".join(parts)


def _caller_name(text: str) -> str:
    match = _NAME.search(text)
    if match is None:
        return ""
    raw = match.group(1).strip()
    parts = [part for part in raw.split() if part.lower() not in _NOT_NAMES]
    if not parts:
        return ""
    if any(part.lower() in _NOT_NAMES for part in raw.split()):
        return ""
    if not all(part[:1].isupper() for part in parts):
        return ""
    return " ".join(parts)


def _trade_word_hit(low: str, word: str) -> bool:
    """Return whether a trade word or its plural appears.

    Args:
        low: Lowercased caller speech.
        word: One trade word or phrase.

    Returns:
        True when the word or the same word with a trailing s is present.
    """
    if " " in word or "/" in word or len(word) <= 3:
        return bool(re.search(rf"\b{re.escape(word)}s?\b", low))
    return bool(re.search(rf"\b{re.escape(word)}\w*", low))


def _street_changed(slots, found: dict[str, str]) -> bool:
    """Return whether speech named a different street than the one already stored.

    Args:
        slots: The current caller slots.
        found: Slots extracted from the latest utterance.

    Returns:
        True when a new street address should replace the stored one.
    """
    incoming = str(found.get("street_address") or "").strip()
    current = slots.get("street_address") if hasattr(slots, "get") else ""
    if not incoming or not current:
        return False
    return incoming.casefold() != str(current).casefold()
