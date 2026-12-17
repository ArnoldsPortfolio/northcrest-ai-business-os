"""When a briefing is due. Morning from 6:00 local time, end of day from 17:00. One of each per local day."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MORNING_HOUR = 6
EVENING_HOUR = 17


def local_now(now: datetime, zone: str) -> datetime:
    try:
        return now.astimezone(ZoneInfo(zone))
    except (ZoneInfoNotFoundError, ValueError):
        return now.astimezone(timezone.utc)


def due(now: datetime, zone: str) -> tuple[str, date] | None:
    """The briefing that should exist right now, or None in the small hours."""
    here = local_now(now, zone)
    if here.hour >= EVENING_HOUR:
        return "evening", here.date()
    if here.hour >= MORNING_HOUR:
        return "morning", here.date()
    return None
