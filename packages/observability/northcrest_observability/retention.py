"""How long observability rows stay. The window is clamped so Postgres cannot grow without bound."""

import os

MIN_DAYS = 14
MAX_DAYS = 30
DEFAULT_DAYS = 21


class RetentionWindow:
    """Reads OBSERVABILITY_RETENTION_DAYS and keeps it inside 14 to 30 days."""

    def days(self, raw: str | None = None) -> int:
        text = os.environ.get("OBSERVABILITY_RETENTION_DAYS", str(DEFAULT_DAYS)) if raw is None else raw
        return _clamp(_parse(text))


def _parse(text: str) -> int:
    try:
        return int(str(text).strip() or DEFAULT_DAYS)
    except ValueError:
        return DEFAULT_DAYS


def _clamp(days: int) -> int:
    return max(MIN_DAYS, min(MAX_DAYS, days))
