"""Dispatch calendar use cases. Tenant id stays in the database session."""

from northcrest_dispatch.access import DispatchAccess
from northcrest_dispatch.errors import DispatchForbidden, DispatchNotFound
from northcrest_dispatch.goals import GoalDraft
from northcrest_dispatch.meetings import MeetingDraft
from northcrest_dispatch.ports import DispatchCalendarPort
from northcrest_dispatch.tabs import TabSelection
from northcrest_dispatch.window import CalendarWindow


class DispatchCalendar:
    """Read the board and change meetings, goals, and the shared tab layout."""

    def __init__(self, store: DispatchCalendarPort, access: DispatchAccess | None = None) -> None:
        self._store = store
        self._access = access or DispatchAccess()
        self._tabs = TabSelection()
        self._meetings = MeetingDraft()
        self._goals = GoalDraft()

    def board(self, role: str, user_id: str, anchor: str, view: str) -> dict:
        self._require_read(role)
        tenant = self._store.tenant_view()
        window = CalendarWindow(anchor, view, str(tenant["timezone"]))
        return {
            "timezone": str(tenant["timezone"]),
            "anchor": anchor,
            "view": window.view,
            "window": {"start": window.start, "end": window.end},
            "tabs": self._tabs.from_stored(tenant.get("dispatch_calendar")),
            "can_manage": self._access.can_manage(role),
            "jobs": self._store.jobs(window.start, window.end, self._access.own_jobs_user(role, user_id)),
            "meetings": self._store.meetings(window.start, window.end),
            "goals": self._store.goals(window.start.date(), window.end.date()),
            "tasks": self._store.tasks(),
        }

    def complete_task(self, role: str, task_id: str) -> dict:
        self._require_manage(role)
        if not self._store.complete_task(task_id):
            raise DispatchNotFound("Task not found")
        return {"id": task_id, "status": "done"}

    def tabs(self, role: str) -> dict:
        self._require_read(role)
        tenant = self._store.tenant_view()
        return self._tabs.from_stored(tenant.get("dispatch_calendar"))

    def save_tabs(self, role: str, tabs: list, default_tab: str) -> dict:
        self._require_manage(role)
        payload = self._tabs.parse_save(tabs, default_tab)
        return self._tabs.from_stored(self._store.save_tabs(payload))

    def create_meeting(self, role: str, user_id: str, raw: dict) -> dict:
        self._require_manage(role)
        return self._store.insert_meeting(self._meetings.parse(raw), user_id)

    def update_meeting(self, role: str, meeting_id: str, raw: dict) -> dict:
        self._require_manage(role)
        row = self._store.update_meeting(meeting_id, self._meetings.parse(raw))
        if row is None:
            raise DispatchNotFound("Meeting not found")
        return row

    def create_goal(self, role: str, user_id: str, raw: dict) -> dict:
        self._require_manage(role)
        return self._store.insert_goal(self._goals.parse(raw), user_id)

    def update_goal(self, role: str, goal_id: str, raw: dict) -> dict:
        self._require_manage(role)
        row = self._store.update_goal(goal_id, self._goals.parse(raw))
        if row is None:
            raise DispatchNotFound("Goal not found")
        return row

    def _require_read(self, role: str) -> None:
        detail = self._access.read_refusal(role)
        if detail is None:
            return
        raise DispatchForbidden(detail)

    def _require_manage(self, role: str) -> None:
        detail = self._access.manage_refusal(role)
        if detail is None:
            return
        raise DispatchForbidden(detail)
