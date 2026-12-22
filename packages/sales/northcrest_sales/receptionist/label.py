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

_LABEL = re.compile(
    r"LABEL\s+needs_person=(yes|no)\s+reason=([a-z_]+)\s+summary=(.*)$",
    re.I | re.M,
)

LABEL_INSTRUCTION = (
    "After your spoken reply, add one final line that the caller must never hear: "
    "LABEL needs_person=yes or no, reason=one of none, person, price_quote, complaint, "
    "billing, refund, warranty, job_status, diagnosis, and a short summary. "
    "Speak first. Put the LABEL line last. Do not say the word LABEL."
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
    """Separate caller speech from the trailing label.

    Args:
        raw: The full model text, which may include a LABEL line.

    Returns:
        The speakable text and a label. A missing or malformed label is invalid
        and does not change the speakable text except for removing a LABEL line.
    """
    text = str(raw or "")
    match = _LABEL.search(text)
    marker = _marker_index(text)
    spoken = text[:marker].strip() if marker is not None else _without_label_lines(text)
    if match is None:
        if "LABEL" in text.upper():
            return spoken, PersonLabel(False, "none", "", False, "The person label was malformed and was ignored.")
        return spoken, PersonLabel(False, "none", "", False, "The person label was missing and was ignored.")
    reason = match.group(2).strip().lower()
    needs = match.group(1).strip().lower() == "yes"
    summary = " ".join(match.group(3).split())
    if reason not in LABEL_REASONS:
        return spoken, PersonLabel(False, "none", "", False, "The person label used an unknown reason and was ignored.")
    if needs and reason == "none":
        return spoken, PersonLabel(False, "none", "", False, "The person label was malformed and was ignored.")
    return spoken, PersonLabel(needs, reason, summary, True, "The person label was read and was not spoken.")


def speakable_chunk(chunk: str, pending: str) -> tuple[str, str]:
    """Hold back text once a LABEL marker starts, so it is never spoken.

    Args:
        chunk: The next streamed text piece.
        pending: Text held from earlier chunks.

    Returns:
        The text that may be spoken now, and the new pending buffer.
    """
    buf = f"{pending}{chunk or ''}"
    marker = _marker_index(buf)
    if marker is None:
        safe, held = _hold_partial_marker(buf)
        return safe, held
    return buf[:marker], buf[marker:]


def _without_label_lines(text: str) -> str:
    """Remove LABEL lines from text that might be spoken.

    Args:
        text: Raw model text.

    Returns:
        Text with LABEL lines removed.
    """
    kept = [line for line in text.splitlines() if not line.strip().upper().startswith("LABEL")]
    return " ".join(part.strip() for part in kept if part.strip())


def _marker_index(text: str) -> int | None:
    """Find the start of a LABEL marker.

    Args:
        text: Buffered stream text.

    Returns:
        The index of LABEL, or None when the marker is not present.
    """
    found = re.search(r"(?i)\bLABEL\b", text)
    if found is None:
        return None
    return found.start()


def _hold_partial_marker(text: str) -> tuple[str, str]:
    """Keep a trailing prefix of LABEL out of speech.

    Args:
        text: Buffered stream text with no complete LABEL marker.

    Returns:
        Speakable text and a held suffix that might become LABEL.
    """
    upper = text.upper()
    for size in range(min(5, len(upper)), 0, -1):
        if "LABEL".startswith(upper[-size:]):
            return text[:-size], text[-size:]
    return text, ""
