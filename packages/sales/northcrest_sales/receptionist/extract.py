"""Pull obvious slots out of caller speech. Code owns the fields."""

from __future__ import annotations

import re

_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
_ZIP = re.compile(r"\b\d{5}\b")
_NAME = re.compile(r"\b(?:i(?:'m| am)|it(?:'s| is)|this is|my name is)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.I)
_ADDRESS = re.compile(r"\b\d{1,5}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Street|St|Avenue|Ave|Road|Rd|Court|Ct|Drive|Dr|Lane|Ln)\b", re.I)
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
    name = _NAME.search(text)
    if name:
        found["caller_name"] = name.group(1).strip()
    address = _ADDRESS.search(text)
    if address:
        found["street_address"] = address.group(0)
    trade = _trade(text)
    if trade:
        found["trade"] = trade
        found["problem_summary"] = text.strip()[:180]
    return found


def _trade(text: str) -> str:
    low = text.lower()
    for trade, words in _TRADE:
        if any(re.search(rf"\b{re.escape(word)}\b", low) for word in words):
            return trade
    return ""
