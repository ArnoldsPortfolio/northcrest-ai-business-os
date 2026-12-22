"""Parse the unspoken person-needed label from the same model turn."""

from __future__ import annotations

import re
from dataclasses import dataclass

LABEL_REASONS = (
    "none",
    "person",
    "price_quote",
    "complaint",
    "billing",
    "refund",
    "warranty",
    "job_status",
    "diagnosis",
)

_LABEL_START = re.compile(r"(?i)(?:\bLABEL\b|\breason\s*=)")
_REASON = re.compile(r"(?i)\breason\s*=\s*([a-z_]+)\b")
_SUMMARY = re.compile(r"(?i)\bsummary\s*=\s*(.*?)(?=\s+\b[a-z_]+\s*=|$)", re.S)
_HOLD_PREFIXES = ("LABEL", "REASON")

LABEL_INSTRUCTION = (
    "Before any spoken reply, write one line that the caller must never hear: "
    "LABEL reason=one of none, person, price_quote, complaint, billing, refund, warranty, "
    "job_status, diagnosis, and summary=a short summary. "
    "none means no person is needed. Code reads yes or no from that reason. "
    "Use none for ordinary turns: asking a technician, plumber, or someone to come out; "
    "booking, moving, or cancelling a visit; the visit or service-call fee, payment methods, "
    "financing, licensing, or insurance; a callback or leaving a note; and saying what they "
    "are not calling about. A quote is the price of a specific repair or installation. "
    "Use diagnosis when the caller asks why something is happening or what is wrong. "
    "Describing a problem while asking for a visit is none. "
    "Put that LABEL line first. Other fields may follow on the same line after the summary. "
    "Then speak. Do not say the word LABEL."
)


@dataclass(frozen=True)
class PersonLabel:
    """Structured label from one model turn. It is never spoken."""

    needs_person: bool
    reason: str
    summary: str
    valid: bool
    message: str


def split_spoken_and_label(raw: str) -> tuple[str, PersonLabel]:
    """Separate caller speech from the person label.

    Args:
        raw: The full model text, which may include a LABEL line or the same
            fields without the LABEL prefix.

    Returns:
        The speakable text and a label. A missing or malformed label is invalid.
        Label fields are removed from the speakable text even when the prefix
        is missing or the values are invalid. Yes or no is derived from the reason.
    """
    text = str(raw or "")
    start = _label_start(text)
    spoken = _spoken_without_label(text, start)
    label_text = _label_span(text, start)
    parsed = _parse_label_fields(label_text)
    if parsed is None:
        if start is not None:
            return spoken, PersonLabel(False, "none", "", False, "The person label was malformed and was ignored.")
        return spoken, PersonLabel(False, "none", "", False, "The person label was missing and was ignored.")
    reason, summary = parsed
    if reason not in LABEL_REASONS:
        return spoken, PersonLabel(False, "none", "", False, "The person label used an unknown reason and was ignored.")
    needs = reason != "none"
    return spoken, PersonLabel(needs, reason, summary, True, "The person label was read and was not spoken.")


def speakable_chunk(chunk: str, pending: str) -> tuple[str, str]:
    """Hold back label text so it is never spoken.

    Args:
        chunk: The next streamed text piece.
        pending: Text held from earlier chunks.

    Returns:
        The text that may be spoken now, and the new pending buffer.
        A LABEL marker, a reason field, or a partial prefix of either
        stays in the pending buffer.
    """
    buf = f"{pending}{chunk or ''}"
    marker = _label_start(buf)
    if marker is None:
        return _hold_partial_marker(buf)
    held = buf[marker:]
    newline = held.find("\n")
    if newline < 0:
        return buf[:marker], held
    spoken_after, still_held = speakable_chunk(held[newline + 1 :], "")
    return f"{buf[:marker]}{spoken_after}", still_held


def speech_contains_label(text: str) -> bool:
    """Return whether caller-facing text still contains internal label fields.

    Args:
        text: Text that would be spoken.

    Returns:
        True when LABEL or a labelled reason field is present.
    """
    heard = str(text or "")
    if re.search(r"(?i)\bLABEL\b", heard):
        return True
    return bool(re.search(r"(?i)\breason\s*=\s*(none|person|price_quote|complaint|billing|refund|warranty|job_status|diagnosis)\b", heard))


def _label_start(text: str) -> int | None:
    """Find the start of a label, with or without the LABEL prefix.

    Args:
        text: Raw or buffered model text.

    Returns:
        The index of the label, or None when no label marker is present.
    """
    found = _LABEL_START.search(text)
    if found is None:
        return None
    return found.start()


def _label_span(text: str, start: int | None) -> str:
    """Return the label line, or an empty string when no label is present.

    Args:
        text: Raw model text.
        start: Label start index, or None.

    Returns:
        The label line only, so a following spoken line is not parsed as summary.
    """
    if start is None:
        return ""
    after = text[start:]
    newline = after.find("\n")
    if newline >= 0:
        return after[:newline]
    return after


def _spoken_without_label(text: str, start: int | None) -> str:
    """Remove the label span and keep the surrounding speech.

    Args:
        text: Raw model text.
        start: Label start index, or None when no marker was found.

    Returns:
        Speakable text with the label line removed.
    """
    if start is None:
        return " ".join(part.strip() for part in text.splitlines() if part.strip())
    before = text[:start]
    after = text[start:]
    newline = after.find("\n")
    rest = after[newline + 1 :] if newline >= 0 else ""
    kept = f"{before} {rest}".strip()
    return " ".join(part.strip() for part in kept.splitlines() if part.strip())


def _parse_label_fields(label_text: str) -> tuple[str, str] | None:
    """Read reason and summary from a tolerant label span.

    Args:
        label_text: Text from the label marker to the end of the label line,
            or an empty string.

    Returns:
        The reason and summary when a reason is present, otherwise None.
        Commas or spaces between fields are accepted. Extra later fields are ignored.
        Yes or no is not read from the model. Values are checked later.
    """
    if not label_text.strip():
        return None
    reason_match = _REASON.search(label_text)
    if reason_match is None:
        return None
    summary_match = _SUMMARY.search(label_text)
    summary = " ".join((summary_match.group(1) if summary_match else "").split())
    summary = summary.strip(" ,;")
    return reason_match.group(1).strip().lower(), summary


def _hold_partial_marker(text: str) -> tuple[str, str]:
    """Keep a trailing prefix of LABEL or reason out of speech.

    Args:
        text: Buffered stream text with no complete label marker.

    Returns:
        Speakable text and a held suffix that might become a label marker.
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
