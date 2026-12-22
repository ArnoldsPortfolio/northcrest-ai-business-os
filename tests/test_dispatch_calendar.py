"""Dispatch calendar rules. No database."""

from datetime import date, datetime, timedelta, timezone

import pytest
from northcrest_dispatch.access import DispatchAccess
from northcrest_dispatch.errors import DispatchForbidden, DispatchRejected
from northcrest_dispatch.goals import GoalDraft
from northcrest_dispatch.meetings import MeetingDraft
from northcrest_dispatch.service import DispatchCalendar
from northcrest_dispatch.tabs import TabSelection
from northcrest_dispatch.window import CalendarWindow


class MemoryStore:
    def __init__(self) -> None:
        self.only_user = "unset"
        self.saved = None

    def tenant_view(self) -> dict:
        return {"timezone": "America/Los_Angeles", "dispatch_calendar": None}

    def jobs(self, start: datetime, end: datetime, only_user: str | None) -> list[dict]:
        self.only_user = only_user
        return []

    def meetings(self, start: datetime, end: datetime, user_id: str) -> list[dict]:
        return []

    def goals(self, start: date, end: date) -> list[dict]:
        return []

    def tasks(self) -> list[dict]:
        return []

    def insert_meeting(self, fields: dict, created_by: str) -> dict:
        return fields

    def update_meeting(self, meeting_id: str, fields: dict, user_id: str) -> dict | None:
        return None

    def insert_goal(self, fields: dict, created_by: str) -> dict:
        return fields

    def update_goal(self, goal_id: str, fields: dict) -> dict | None:
        return None

    def save_tabs(self, payload: dict) -> dict:
        self.saved = payload
        return payload


def test_missing_layout_shows_every_tab() -> None:
    layout = TabSelection().from_stored(None)
    assert layout["tabs"] == ["jobs", "meetings", "goals", "personal", "all"]
    assert layout["default_tab"] == "jobs"


def test_save_keeps_the_order_the_company_chose() -> None:
    layout = TabSelection().parse_save(["goals", "jobs", "goals"], "goals")
    assert layout == {"tabs": ["goals", "jobs"], "default_tab": "goals"}


def test_unknown_tab_is_rejected() -> None:
    with pytest.raises(DispatchRejected):
        TabSelection().parse_save(["jobs", "payroll"], "jobs")


def test_empty_selection_is_rejected() -> None:
    with pytest.raises(DispatchRejected):
        TabSelection().parse_save([], "jobs")


def test_default_tab_falls_back_to_the_first_visible_tab() -> None:
    layout = TabSelection().parse_save(["meetings"], "jobs")
    assert layout["default_tab"] == "meetings"


def test_week_starts_on_sunday_in_the_tenant_zone() -> None:
    window = CalendarWindow("2026-12-16", "week", "America/Los_Angeles")
    assert window.start.date() == date(2026, 12, 13)
    assert window.end - window.start == timedelta(days=7)


def test_month_grid_includes_the_leading_sunday() -> None:
    window = CalendarWindow("2026-12-13", "month", "America/Los_Angeles")
    assert window.start.date() == date(2026, 11, 29)
    assert window.end - window.start == timedelta(days=42)


def test_bad_anchor_and_view_are_rejected() -> None:
    with pytest.raises(DispatchRejected):
        CalendarWindow("13-12-2026", "week", "America/Los_Angeles")
    with pytest.raises(DispatchRejected):
        CalendarWindow("2026-12-13", "year", "America/Los_Angeles")


def test_meeting_must_end_after_it_starts() -> None:
    start = datetime(2026, 12, 13, 17, tzinfo=timezone.utc)
    with pytest.raises(DispatchRejected):
        MeetingDraft().parse({"title": "Huddle", "starts_at": start, "ends_at": start})


def test_goal_progress_stays_between_zero_and_one_hundred() -> None:
    draft = {"title": "Cut callbacks", "year": 2026, "quarter": 4, "status": "on_track", "progress": 40}
    assert GoalDraft().parse(draft)["goal_year"] == 2026
    with pytest.raises(DispatchRejected):
        GoalDraft().parse({**draft, "progress": 140})


def test_technician_board_filters_jobs_to_that_user() -> None:
    store = MemoryStore()
    DispatchCalendar(store).board("technician", "user-riley", "2026-12-13", "day")
    assert store.only_user == "user-riley"


def test_owner_board_includes_every_technician() -> None:
    store = MemoryStore()
    board = DispatchCalendar(store).board("owner", "user-jordan", "2026-12-13", "week")
    assert store.only_user is None
    assert board["can_manage"] is True
    assert board["tabs"]["tabs"] == ["jobs", "meetings", "goals", "personal", "all"]


def test_appointments_read_uses_the_same_jobs_query_as_the_board() -> None:
    store = MemoryStore()
    calendar = DispatchCalendar(store)
    board = calendar.board("owner", "user-jordan", "2026-12-13", "day")
    visits = calendar.appointments("owner", "user-jordan", "2026-12-13", "day")
    assert visits["appointments"] == board["jobs"]
    assert visits["timezone"] == board["timezone"]
    assert store.only_user is None


def test_technician_cannot_create_a_meeting() -> None:
    with pytest.raises(DispatchForbidden):
        DispatchCalendar(MemoryStore()).create_meeting("technician", "user-riley", {})


def test_platform_admin_cannot_save_tabs() -> None:
    with pytest.raises(DispatchForbidden):
        DispatchCalendar(MemoryStore()).save_tabs("platform_admin", ["jobs"], "jobs")


def test_dispatcher_can_manage() -> None:
    assert DispatchAccess().can_manage("dispatcher") is True
    assert DispatchAccess().can_manage("technician") is False


def test_chat_meeting_can_be_personal() -> None:
    from northcrest_assistant.calendar_intake import clean_meeting

    fields, _ = clean_meeting({"title": "Dentist", "starts_at": "2031-03-12T09:00:00", "calendar": "personal"}, "America/Los_Angeles")
    assert fields["calendar"] == "personal"
    fields, _ = clean_meeting({"title": "Huddle", "starts_at": "2031-03-12T09:00:00"}, "America/Los_Angeles")
    assert fields["calendar"] == "team"
