"""RFC-style email checks used by chat saves. Wrapping punctuation is stripped first."""

import re

# Local part may include +, dots, and tags. Domain may be a subdomain. TLD may be .com, .co, .example, and similar.
_EMAIL = re.compile(
    r"^[A-Z0-9._%+\-]+@[A-Z0-9](?:[A-Z0-9\-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9\-]*[A-Z0-9])?)+$",
    re.I,
)
_WRAP = re.compile(r"^[\s<(\[]+|[>\])\s.,;:]+$")
_ANGLE = re.compile(r"<([^<>]+@[^<>]+)>")


def normalize_email(value: object) -> str:
    """Pull a bare address out of common wrapping, then lowercase it."""
    text = str(value or "").strip()
    angled = _ANGLE.search(text)
    if angled:
        text = angled.group(1).strip()
    text = _WRAP.sub("", text).strip().strip("\"'")
    return text.lower()


def valid_email(value: object) -> bool:
    """True for a standard address, including .com, .example, subdomains, and + tags."""
    email = normalize_email(value)
    if not email or len(email) > 200 or ".." in email:
        return False
    if email.startswith(".") or email.endswith(".") or "@." in email or ".@" in email:
        return False
    return bool(_EMAIL.match(email))
