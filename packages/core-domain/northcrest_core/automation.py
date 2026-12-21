"""Per-company automation schedule: timezone, briefings, reminder offsets, and the send window."""

from dataclasses import dataclass, replace
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from northcrest_core.send_window import DEFAULT_END_HOUR, DEFAULT_START_HOUR, DEFAULT_ZONE

DEFAULT_MORNING_HOUR = 6
DEFAULT_EVENING_HOUR = 17
DEFAULT_OFFSETS = (24, 2)
MIN_OFFSETS = 1
MAX_OFFSETS = 4
MAX_OFFSET_HOURS = 168


class AutomationRejected(ValueError):
    """A setting was missing or outside the allowed range."""


@dataclass(frozen=True)
class AutomationSettings:
    timezone: str = DEFAULT_ZONE
    morning_briefing_hour: int = DEFAULT_MORNING_HOUR
    evening_briefing_hour: int = DEFAULT_EVENING_HOUR
    briefings_enabled: bool = True
    appointment_reminders_enabled: bool = True
    appointment_reminder_offsets_hours: tuple[int, ...] = DEFAULT_OFFSETS
    send_window_start_hour: int = DEFAULT_START_HOUR
    send_window_end_hour: int = DEFAULT_END_HOUR

    def as_dict(self) -> dict:
        return {
            "timezone": self.timezone,
            "morning_briefing_hour": self.morning_briefing_hour,
            "evening_briefing_hour": self.evening_briefing_hour,
            "briefings_enabled": self.briefings_enabled,
            "appointment_reminders_enabled": self.appointment_reminders_enabled,
            "appointment_reminder_offsets_hours": list(self.appointment_reminder_offsets_hours),
            "send_window_start_hour": self.send_window_start_hour,
            "send_window_end_hour": self.send_window_end_hour,
            "quiet_hours_start_hour": self.send_window_end_hour,
        }


def defaults() -> AutomationSettings:
    return AutomationSettings()


def from_row(row: dict | None, fallback_zone: str = DEFAULT_ZONE) -> AutomationSettings:
    if not row:
        return replace(defaults(), timezone=_zone_or_default(fallback_zone))
    offsets = tuple(int(item) for item in (row.get("appointment_reminder_offsets_hours") or DEFAULT_OFFSETS))
    return AutomationSettings(
        timezone=_zone_or_default(str(row.get("timezone") or fallback_zone)),
        morning_briefing_hour=int(row.get("morning_briefing_hour", DEFAULT_MORNING_HOUR)),
        evening_briefing_hour=int(row.get("evening_briefing_hour", DEFAULT_EVENING_HOUR)),
        briefings_enabled=bool(row.get("briefings_enabled", True)),
        appointment_reminders_enabled=bool(row.get("appointment_reminders_enabled", True)),
        appointment_reminder_offsets_hours=offsets or DEFAULT_OFFSETS,
        send_window_start_hour=int(row.get("send_window_start_hour", DEFAULT_START_HOUR)),
        send_window_end_hour=int(row.get("send_window_end_hour", DEFAULT_END_HOUR)),
    )


def merge(current: AutomationSettings, raw: dict) -> AutomationSettings:
    """Apply a partial update and validate the result."""
    data = current.as_dict()
    for key in (
        "timezone",
        "morning_briefing_hour",
        "evening_briefing_hour",
        "briefings_enabled",
        "appointment_reminders_enabled",
        "appointment_reminder_offsets_hours",
        "send_window_start_hour",
        "send_window_end_hour",
    ):
        if key in raw and raw[key] is not None:
            data[key] = raw[key]
    if "quiet_hours_start_hour" in raw and raw["quiet_hours_start_hour"] is not None and "send_window_start_hour" not in raw:
        data["send_window_start_hour"] = raw["quiet_hours_start_hour"]
    return validate(data)


def validate(raw: dict) -> AutomationSettings:
    zone = _require_zone(raw.get("timezone", DEFAULT_ZONE))
    morning = _hour(raw.get("morning_briefing_hour", DEFAULT_MORNING_HOUR), "Morning briefing hour")
    evening = _hour(raw.get("evening_briefing_hour", DEFAULT_EVENING_HOUR), "Evening briefing hour")
    start = _hour(raw.get("send_window_start_hour", DEFAULT_START_HOUR), "Send window start")
    end = _hour(raw.get("send_window_end_hour", DEFAULT_END_HOUR), "Send window end")
    if start >= end:
        raise AutomationRejected("The send window must start before it ends, for example 9 to 19.")
    if morning >= evening:
        raise AutomationRejected("The morning briefing must be earlier than the evening briefing.")
    offsets = _offsets(raw.get("appointment_reminder_offsets_hours", list(DEFAULT_OFFSETS)))
    return AutomationSettings(
        timezone=zone,
        morning_briefing_hour=morning,
        evening_briefing_hour=evening,
        briefings_enabled=_flag(raw.get("briefings_enabled", True), "Briefings"),
        appointment_reminders_enabled=_flag(raw.get("appointment_reminders_enabled", True), "Appointment reminders"),
        appointment_reminder_offsets_hours=offsets,
        send_window_start_hour=start,
        send_window_end_hour=end,
    )


def _require_zone(value: object) -> str:
    name = str(value or "").strip() or DEFAULT_ZONE
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise AutomationRejected("Use a time zone like America/Los_Angeles.") from None
    return name


def _zone_or_default(value: str) -> str:
    try:
        return _require_zone(value)
    except AutomationRejected:
        return DEFAULT_ZONE


def _hour(value: object, label: str) -> int:
    try:
        hour = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise AutomationRejected(f"{label} must be a whole hour from 0 to 23.") from None
    if hour < 0 or hour > 23:
        raise AutomationRejected(f"{label} must be a whole hour from 0 to 23.")
    return hour


def _flag(value: object, label: str) -> bool:
    if isinstance(value, bool):
        return value
    raise AutomationRejected(f"{label} must be on or off.")


def _offsets(value: object) -> tuple[int, ...]:
    if isinstance(value, str):
        parts = [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]
        value = parts
    if not isinstance(value, (list, tuple)):
        raise AutomationRejected("Reminder times must be a list of hours before the appointment.")
    hours = [_positive_hour(item) for item in value]
    unique = tuple(sorted(set(hours), reverse=True))
    if len(unique) < MIN_OFFSETS or len(unique) > MAX_OFFSETS:
        raise AutomationRejected("Choose between 1 and 4 reminder times.")
    return unique


def _positive_hour(value: object) -> int:
    try:
        hours = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise AutomationRejected("Each reminder must be a whole number of hours.") from None
    if hours < 1 or hours > MAX_OFFSET_HOURS:
        raise AutomationRejected("Each reminder must be between 1 and 168 hours before the appointment.")
    return hours
