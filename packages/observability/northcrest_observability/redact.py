"""Strip secrets and personal data before a log line is stored or shown."""

import re

from northcrest_observability import redact_prompt

_SECRET = re.compile(r"(?i)\b(?:api[_-]?key|secret|password|passwd|token|authorization|bearer)\b(?:\s*[:=]\s*|\s+)(\S+)")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]+")
_LONG_TOKEN = re.compile(r"\b(?:sk|rk|pk)[-_][A-Za-z0-9]{8,}\b")


class LogRedactor:
    """One cleaned sentence. Empty input stays empty."""

    def clean(self, text: str, limit: int = 500) -> str:
        cleaned = redact_prompt(text or "")
        cleaned = _BEARER.sub("Bearer [redacted-secret]", cleaned)
        cleaned = _SECRET.sub(_hide_secret, cleaned)
        cleaned = _LONG_TOKEN.sub("[redacted-secret]", cleaned)
        return cleaned[:limit]


def _hide_secret(match: re.Match[str]) -> str:
    whole = match.group(0)
    value = match.group(1)
    return whole[: -len(value)] + "[redacted-secret]"
