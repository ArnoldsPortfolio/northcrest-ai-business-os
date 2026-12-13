"""Day, week, and month windows in the tenant's time zone. Weeks start on Sunday."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from northcrest_dispatch.errors import DispatchRejected

_SPANS = {"day": 1, "week": 7, "month": 42}
_FALLBACK = "America/Los_Angeles"


class CalendarWindow:
    """The inclusive start and exclusive end of the grid the desk asked to see."""

    def __init__(self, anchor: str, view: str, timezone_name: str) -> None:
        self.view = _view(view)
        self.zone = _zone(timezone_name)
        self.anchor = _anchor(anchor)
        start_day = _grid_start(self.anchor, self.view)
        self.start = datetime.combine(start_day, time.min, tzinfo=self.zone)
        self.end = self.start + timedelta(days=_SPANS[self.view])


def _view(view: str) -> str:
    if view not in _SPANS:
        raise DispatchRejected("View must be day, week, or month")
    return view


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return ZoneInfo(_FALLBACK)


def _anchor(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DispatchRejected("Anchor must be a calendar date") from None


def _grid_start(day: date, view: str) -> date:
    if view == "day":
        return day
    if view == "week":
        return _sunday_on_or_before(day)
    return _sunday_on_or_before(day.replace(day=1))


def _sunday_on_or_before(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % 7)
