"""The owner can change briefing times, reminder offsets, and the send window from chat. One save, then the worker uses the stored rule."""

from northcrest_core.automation import AutomationRejected, merge

from northcrest_assistant.schemas import ToolSpec

TOOL = "update_automation_schedule"

RULES = (
    "Automation schedule: when the owner asks to change briefing times, reminder hours, the time zone, or automatic send hours, "
    "call update_automation_schedule once with only the fields they named. "
    "Default reminders are 24 hours and 2 hours before the appointment. Automatic customer texts send only between 9:00 AM and 7:00 PM local time. "
    "Never say the schedule was saved unless the tool returned saved true."
)

SPEC = ToolSpec(
    TOOL,
    "Update this company's automation schedule: time zone, briefing hours, appointment reminder offsets, and the send window.",
    {
        "type": "object",
        "properties": {
            "timezone": {"type": "string"},
            "morning_briefing_hour": {"type": "integer"},
            "evening_briefing_hour": {"type": "integer"},
            "briefings_enabled": {"type": "boolean"},
            "appointment_reminders_enabled": {"type": "boolean"},
            "appointment_reminder_offsets_hours": {"type": "array", "items": {"type": "integer"}},
            "send_window_start_hour": {"type": "integer"},
            "send_window_end_hour": {"type": "integer"},
        },
        "additionalProperties": False,
    },
)


def apply_update(store, args: dict) -> dict:
    try:
        saved = store.save(merge(store.load(), args))
    except AutomationRejected as exc:
        return {"saved": False, "reason": str(exc)}
    return {"saved": True, **saved.as_dict(), "seen_in": "Settings, Automation Schedule and Reminders"}
