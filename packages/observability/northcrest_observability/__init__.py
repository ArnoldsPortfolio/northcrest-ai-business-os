"""Redaction helpers. Traces carry ids, not message bodies."""

import re

_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_BANK = re.compile(r"\b(?:account|acct)[:\s#]*\d{8,17}\b", re.IGNORECASE)
_ROUTING = re.compile(r"\b(?:routing|aba)[:\s#]*\d{9}\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_ADDRESS = re.compile(
    r"\b\d{1,6}\s+(?:[A-Za-z0-9.'-]+\s){1,4}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Way|Place|Pl)\b\.?",
    re.IGNORECASE,
)
_LONG_NUMBER = re.compile(r"\d{13,19}")
_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b")


def redact_prompt(text: str) -> str:
    """Strip personal data before text is sent to a model or written to a trace."""
    cleaned = text or ""
    cleaned = _SSN.sub("[redacted-ssn]", cleaned)
    cleaned = _BANK.sub("[redacted-bank]", cleaned)
    cleaned = _ROUTING.sub("[redacted-routing]", cleaned)
    cleaned = _EMAIL.sub("[redacted-email]", cleaned)
    cleaned = _ADDRESS.sub("[redacted-address]", cleaned)
    cleaned = _LONG_NUMBER.sub("[redacted-number]", cleaned)
    return _PHONE.sub("[redacted-phone]", cleaned)


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return "***"
    return f"***{digits[-4:]}"
