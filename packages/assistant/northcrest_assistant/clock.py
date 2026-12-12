"""Clock used when a turn needs a timestamp. Quiet-hours holds arrive in a later phase."""

from datetime import datetime, timezone


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
