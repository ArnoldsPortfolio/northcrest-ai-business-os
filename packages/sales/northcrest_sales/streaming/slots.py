"""Open appointment windows. Pure: the database is asked elsewhere."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

SLOT_MINUTES = 60
LOOKAHEAD_DAYS = 5
MAX_OFFERED = 4
_WEEKDAYS = {"monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6, "sunday": 7}


def open_windows(now: datetime, zone: str, settings: dict, days: int = LOOKAHEAD_DAYS) -> list[tuple[datetime, datetime]]:
    local = ZoneInfo(zone or "America/Los_Angeles")
    earliest = now.astimezone(local) + timedelta(minutes=15)
    start_time = _clock(settings.get("open_start"), time(8, 0))
    end_time = _clock(settings.get("open_end"), time(18, 0))
    open_days = _days(settings.get("open_days"))
    windows: list[tuple[datetime, datetime]] = []
    for offset in range(days):
        _collect_day(windows, earliest.date() + timedelta(days=offset), earliest, local, open_days, start_time, end_time)
    return windows


def free_slots(windows: list[tuple[datetime, datetime]], technicians: list[dict], busy: list[dict]) -> list[dict]:
    offered: list[dict] = []
    for start, end in windows:
        _offer_window(offered, start, end, technicians, busy)
        if len(offered) >= MAX_OFFERED:
            return offered[:MAX_OFFERED]
    return offered


def filter_hint(slots: list[dict], hint: str, zone: str) -> list[dict]:
    text = hint.lower().strip()
    if not text:
        return slots
    day = _weekday(text)
    picked = [slot for slot in slots if _hint_ok(slot, day, text, zone)]
    return picked or slots


def spoken_time(moment: datetime, zone: str) -> str:
    local = moment.astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{local.strftime('%A, %B')} {local.day} at {hour}:{local.strftime('%M %p')}"


def slot_id(technician_id: str, starts_at: datetime) -> str:
    stamp = starts_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{technician_id}~{stamp}"


def _collect_day(windows, day, earliest, zone, open_days, start_time, end_time) -> None:
    if day.isoweekday() not in open_days:
        return
    cursor = datetime.combine(day, start_time, tzinfo=zone)
    stop = datetime.combine(day, end_time, tzinfo=zone)
    while cursor + timedelta(minutes=SLOT_MINUTES) <= stop:
        if cursor >= earliest:
            end = cursor + timedelta(minutes=SLOT_MINUTES)
            windows.append((cursor.astimezone(timezone.utc), end.astimezone(timezone.utc)))
        cursor += timedelta(minutes=SLOT_MINUTES)


def _offer_window(offered, start, end, technicians, busy) -> None:
    for tech in technicians:
        tech_id = str(tech["id"])
        if _overlaps(tech_id, start, end, busy):
            continue
        offered.append(
            {
                "slot_id": slot_id(tech_id, start),
                "technician_id": tech_id,
                "technician_name": str(tech.get("full_name") or "a technician"),
                "starts_at": start,
                "ends_at": end,
            }
        )
        if len(offered) >= MAX_OFFERED:
            return


def _overlaps(technician_id: str, start: datetime, end: datetime, busy: list[dict]) -> bool:
    for item in busy:
        if str(item["technician_id"]) != technician_id:
            continue
        if item["starts_at"] < end and item["ends_at"] > start:
            return True
    return False


def _hint_ok(slot: dict, day: int | None, text: str, zone: str) -> bool:
    local = slot["starts_at"].astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    if day and local.isoweekday() != day:
        return False
    if "morning" in text and local.hour >= 12:
        return False
    if "afternoon" in text and (local.hour < 12 or local.hour >= 17):
        return False
    return True


def _weekday(text: str) -> int | None:
    for name, number in _WEEKDAYS.items():
        if name in text:
            return number
    return None


def _days(value: object) -> set[int]:
    return {int(part) for part in str(value or "").split(",") if part.strip().isdigit() and 1 <= int(part) <= 7}


def _clock(value: object, default: time) -> time:
    if isinstance(value, time):
        return value.replace(tzinfo=None)
    try:
        return time.fromisoformat(str(value)[:8])
    except ValueError:
        return default
