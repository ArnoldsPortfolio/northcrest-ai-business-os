"""When a briefing is due. Defaults: morning from 6:00 local time, end of day from 17:00. One of each per local day."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MORNING_HOUR = 6
EVENING_HOUR = 17


def local_now(now: datetime, zone: str) -> datetime:
    try:
        return now.astimezone(ZoneInfo(zone))
    except (ZoneInfoNotFoundError, ValueError):
        return now.astimezone(timezone.utc)


def due(
    now: datetime,
    zone: str,
    morning_hour: int = MORNING_HOUR,
    evening_hour: int = EVENING_HOUR,
    enabled: bool = True,
) -> tuple[str, date] | None:
    """The briefing that should exist right now, or None in the small hours or when briefings are off."""
    if not enabled:
        return None
    here = local_now(now, zone)
    if here.hour >= evening_hour:
        return "evening", here.date()
    if here.hour >= morning_hour:
        return "morning", here.date()
    return None
