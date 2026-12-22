"""Pull obvious slots out of caller speech. Code owns the fields."""

from __future__ import annotations

import re

_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
_ZIP = re.compile(r"\b\d{5}\b")
_NAME = re.compile(
    r"\b(?:my name is|this is|i(?:'m| am)|it(?:'s| is))\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)",
    re.I,
)
_ADDRESS = re.compile(
    r"\b\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Street|St|Avenue|Ave|Road|Rd|Court|Ct|Drive|Dr|Lane|Ln)\b",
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
    ("hvac", ("ac", "a/c", "air conditioning", "furnace", "heat pump", "hvac")),
    ("plumbing", ("plumb", "leak", "drain", "water heater", "pipe")),
    ("electrical", ("electric", "outlet", "breaker", "spark")),
    ("roofing", ("roof", "shingle")),
    ("pest", ("pest", "termite", "rodent", "roach")),
)


def slots_from_speech(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    phone = _PHONE.search(text)
    if phone:
        found["callback_phone"] = "".join(ch for ch in phone.group(0) if ch.isdigit())
    zip_code = _ZIP.search(text)
    if zip_code:
        found["zip_or_area"] = zip_code.group(0)
    name = _caller_name(text)
    if name:
        found["caller_name"] = name
    address = _ADDRESS.search(text)
    if address:
        found["street_address"] = address.group(0)
    trade = _trade(text)
    if trade:
        found["trade"] = trade
        found["problem_summary"] = text.strip()[:180]
    return found


def apply_speech(slots, text: str) -> None:
    """Fill empty slots. A correction replaces the named field."""
    found = slots_from_speech(text)
    if _CORRECTION.search(text):
        _apply_correction(slots, found)
        return
    slots.apply(found)


def _apply_correction(slots, found: dict[str, str]) -> None:
    for name, value in found.items():
        if slots.filled(name) and slots.get(name) != value:
            slots.correct(name, value)
            continue
        slots.apply({name: value})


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


def _trade(text: str) -> str:
    low = text.lower()
    for trade, words in _TRADE:
        if any(re.search(rf"\b{re.escape(word)}\b", low) for word in words):
            return trade
    return ""
