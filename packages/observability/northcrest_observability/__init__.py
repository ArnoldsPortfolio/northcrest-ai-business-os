"""Redaction helpers. Traces carry ids, not message bodies."""

import re

_LONG_NUMBER = re.compile(r"\d{13,19}")
_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b")


def redact_prompt(text: str) -> str:
    """Strip card-like numbers and phone numbers before text is sent to a model."""
    cleaned = _LONG_NUMBER.sub("[redacted-number]", text or "")
    return _PHONE.sub("[redacted-phone]", cleaned)


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return "***"
    return f"***{digits[-4:]}"
