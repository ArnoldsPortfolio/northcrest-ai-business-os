"""When an automated outbound message may leave. Default window is 9:00 AM to 7:00 PM local time."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_START_HOUR = 9
DEFAULT_END_HOUR = 19
DEFAULT_ZONE = "America/Los_Angeles"


@dataclass(frozen=True)
class SendWindow:
    start_hour: int = DEFAULT_START_HOUR
    end_hour: int = DEFAULT_END_HOUR

    def allows(self, local: datetime) -> bool:
        return self.start_hour <= local.hour < self.end_hour


@dataclass(frozen=True)
class SendDecision:
    allowed: bool
    send_at: datetime
    reason: str


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_ZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_ZONE)


def local_now(now: datetime, zone: str) -> datetime:
    return now.astimezone(zone_of(zone))


def decide(now: datetime, zone: str, window: SendWindow | None = None) -> SendDecision:
    """Send now, or hold until the next window opening in the company's time zone."""
    chosen = window or SendWindow()
    local = local_now(now, zone)
    if chosen.allows(local):
        return SendDecision(True, now.astimezone(timezone.utc), "allowed")
    opens = _next_open(local, chosen.start_hour)
    return SendDecision(False, opens.astimezone(timezone.utc), "quiet_hours")


def _next_open(local: datetime, start_hour: int) -> datetime:
    opens = local.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    if opens <= local:
        opens += timedelta(days=1)
    return opens
