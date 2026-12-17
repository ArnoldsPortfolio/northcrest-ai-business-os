"""Putting a meeting on the company calendar from chat. The owner asking for it is the permission."""

from datetime import datetime, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from northcrest_assistant.schemas import ToolSpec

TOOL = "schedule_meeting"

RULES = (
    "Scheduling: when the owner asks you to schedule or add a meeting or appointment to the calendar, call schedule_meeting yourself. "
    "Do not ask the owner to confirm: asking for it is the permission. "
    "Ask a short question only if the title, the day or the time is missing. "
    "Times are in the company time zone given in the current time line. Resolve words like tomorrow from that line. "
    "Never say a meeting is scheduled unless schedule_meeting returned scheduled true. "
    "Use calendar personal only when the owner says it is personal, private or just for them. Otherwise leave it as team. "
    "After it succeeds, say when it is and which Calendar tab it is on: Team meetings, or Personal."
)

SPEC = ToolSpec(
    TOOL,
    "Add one meeting to the company calendar (the Team meetings tab).",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "starts_at": {"type": "string", "description": "ISO 8601 local time, for example 2026-12-18T13:00:00."},
            "duration_minutes": {"type": "integer", "description": "15 to 480. Default 60."},
            "location": {"type": "string"},
            "notes": {"type": "string"},
            "calendar": {"type": "string", "enum": ["team", "personal"], "description": "personal keeps it private to the owner. Default team."},
        },
        "required": ["title", "starts_at"],
        "additionalProperties": False,
    },
)


class CalendarWriter(Protocol):
    def zone(self) -> str: ...

    def create(self, fields: dict, user_id: str) -> dict: ...


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def now_line(zone: str, now: datetime | None = None) -> str:
    local = (now or datetime.now(timezone.utc)).astimezone(zone_of(zone))
    return f"Current time: {local.strftime('%A %Y-%m-%d %H:%M')} ({zone_of(zone).key})."


def clean_meeting(args: dict, zone: str, now: datetime | None = None) -> tuple[dict, str]:
    """Returns the fields to save, or a plain reason the model can use to ask again."""
    title = " ".join(str(args.get("title") or "").split())[:160]
    if not title:
        return {}, "A title is needed. Ask the owner what the meeting is."
    try:
        start = datetime.fromisoformat(str(args.get("starts_at") or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return {}, "The start time was not understood. Ask the owner for the day and time."
    if start.tzinfo is None:
        start = start.replace(tzinfo=zone_of(zone))
    try:
        minutes = min(max(int(args.get("duration_minutes") or 60), 15), 480)
    except (TypeError, ValueError):
        minutes = 60
    return {
        "title": title,
        "notes": str(args.get("notes") or "").strip()[:4000],
        "location": str(args.get("location") or "").strip()[:160],
        "starts_at": start,
        "ends_at": start + timedelta(minutes=minutes),
        "calendar": "personal" if args.get("calendar") == "personal" else "team",
    }, ""
