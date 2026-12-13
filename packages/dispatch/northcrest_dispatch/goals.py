"""A quarterly goal belongs to one calendar quarter and a progress mark."""

from northcrest_dispatch.errors import DispatchRejected
from northcrest_dispatch.fields import clean_text, clean_title

STATUSES = frozenset({"planned", "on_track", "at_risk", "done"})


class GoalDraft:
    def parse(self, raw: dict) -> dict:
        status = raw.get("status") or "planned"
        if status not in STATUSES:
            raise DispatchRejected("Status must be planned, on track, at risk, or done")
        return {
            "title": clean_title(raw.get("title")),
            "detail": clean_text(raw.get("detail"), 4000, "Detail"),
            "goal_year": _year(raw.get("year")),
            "quarter": _quarter(raw.get("quarter")),
            "status": status,
            "progress": _progress(raw.get("progress", 0)),
        }


def _year(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DispatchRejected("Year must be a whole number")
    if value < 2000 or value > 2100:
        raise DispatchRejected("Year is out of range")
    return value


def _quarter(value: object) -> int:
    if value not in (1, 2, 3, 4):
        raise DispatchRejected("Quarter must be 1, 2, 3, or 4")
    return int(value)


def _progress(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DispatchRejected("Progress is a whole number from 0 to 100")
    if value < 0 or value > 100:
        raise DispatchRejected("Progress is a whole number from 0 to 100")
    return value
