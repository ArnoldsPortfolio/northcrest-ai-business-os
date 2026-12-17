import json
from datetime import datetime, timezone

from northcrest_assistant import calendar_intake
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools


class _Calendar:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def zone(self) -> str:
        return "America/Los_Angeles"

    def create(self, fields: dict, user_id: str) -> dict:
        self.saved.append({**fields, "by": user_id})
        return {"id": "m1"}


def _call(**arguments) -> dict:
    return {"id": "c1", "name": "schedule_meeting", "arguments": json.dumps(arguments)}


def test_a_time_without_an_offset_is_read_in_the_company_zone() -> None:
    fields, reason = calendar_intake.clean_meeting({"title": "Review", "starts_at": "2026-12-18T13:00:00"}, "America/Los_Angeles")
    assert reason == ""
    assert fields["starts_at"].utcoffset().total_seconds() == -8 * 3600
    assert (fields["ends_at"] - fields["starts_at"]).seconds == 3600


def test_missing_title_or_bad_time_is_a_reason_to_ask_again() -> None:
    assert "title" in calendar_intake.clean_meeting({"starts_at": "2026-12-18T13:00:00"}, "UTC")[1]
    assert "time" in calendar_intake.clean_meeting({"title": "x", "starts_at": "tomorrow"}, "UTC")[1]


def test_now_line_names_the_company_zone() -> None:
    line = calendar_intake.now_line("America/Los_Angeles", datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc))
    assert "2026-12-17 12:00" in line and "America/Los_Angeles" in line


def test_the_meeting_is_saved_with_no_second_permission() -> None:
    calendar = _Calendar()
    tokens = ScriptedToolTokens([(_call(title="Planning", starts_at="2026-12-18T09:30:00", duration_minutes=45),), ("Done.",)])
    loop = ToolLoop(ToolRunner(object(), object()), tokens, build_write_tools(None, calendar, None, "user-1"))  # type: ignore[arg-type]
    items = list(loop.run([]))
    assert [i["state"] for i in items if isinstance(i, dict)] == ["active", "done"]
    assert items[0]["label"] == "Adding it to the calendar"
    assert calendar.saved[0]["by"] == "user-1" and calendar.saved[0]["title"] == "Planning"
    assert '"scheduled": true' in tokens.seen[1][-1]["content"]


def test_a_failed_meeting_never_reports_scheduled() -> None:
    calendar = _Calendar()
    tokens = ScriptedToolTokens([(_call(title="", starts_at="2026-12-18T09:30:00"),), ("What is it called?",)])
    loop = ToolLoop(ToolRunner(object(), object()), tokens, build_write_tools(None, calendar, None, "u"))  # type: ignore[arg-type]
    assert [i["state"] for i in loop.run([]) if isinstance(i, dict)] == ["active", "failed"]
    assert calendar.saved == []
