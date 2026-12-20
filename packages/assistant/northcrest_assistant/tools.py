"""Read-only tools. None of them send, book, price, or change settings."""

from datetime import datetime, timedelta, timezone

from northcrest_assistant.agent_catalog import PLACEHOLDER_REASON, PLACEHOLDER_TOOLS
from northcrest_assistant.ports import ClockPort, FleetReadPort
from northcrest_assistant.schemas import ToolSpec

_KINDS = ("leads", "quotes", "invoices", "appointments", "escalations", "jobs", "reviews", "payments")
_EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}
_LISTS = {
    "list_leads": "leads",
    "list_quotes": "quotes",
    "list_invoices": "invoices",
    "list_appointments": "appointments",
    "list_escalations": "escalations",
    "list_jobs": "jobs",
    "list_reviews": "reviews",
    "list_payments": "payments",
}


_MAX_DAYS = 366


def _day(value) -> datetime | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class ToolCatalog:
    def definitions(self) -> tuple[ToolSpec, ...]:
        return (
            ToolSpec("fleet_counts", "Open counts for this tenant, including how many customers the Customers page lists.", _EMPTY),
            ToolSpec(
                "find_person",
                "Look up a person by name among this company's contacts and leads. Use this when the owner asks to look someone up.",
                {
                    "type": "object",
                    "properties": {"name": {"type": "string", "description": "The person's name, or part of it."}},
                    "required": ["name"],
                    "additionalProperties": False,
                },
            ),
            ToolSpec("fleet_metrics", "Agent metrics for this tenant.", _EMPTY),
            ToolSpec(
                "fleet_activity",
                "Recent agent and staff activity.",
                {"type": "object", "properties": {"limit": {"type": "integer"}}, "additionalProperties": False},
            ),
            ToolSpec(
                "list_records",
                "Read one fleet record kind. Kinds: leads, quotes, invoices, appointments, escalations.",
                {
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "enum": list(_KINDS)},
                        "limit": {"type": "integer"},
                    },
                    "required": ["kind"],
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "recent_events",
                "Recent domain events for this tenant. Payloads are ids and statuses.",
                {"type": "object", "properties": {"limit": {"type": "integer"}}, "additionalProperties": False},
            ),
            ToolSpec(
                "sales_summary",
                "Money received and best-selling items for one period. Dates are YYYY-MM-DD. Start is included, end is not. "
                "At most 366 days. Leave both out for this month so far.",
                {
                    "type": "object",
                    "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "upcoming_schedule",
                "Meetings and appointments coming up, soonest first. Times are in the company time zone.",
                {
                    "type": "object",
                    "properties": {"days": {"type": "integer", "description": "How many days ahead, 1 to 31. Default 7."}},
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "revenue_snapshot",
                "Revenue, number of sales, new leads and percent of the monthly revenue goal. Dates are YYYY-MM-DD. Leave both out for this month so far.",
                {
                    "type": "object",
                    "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "propose_banned_term",
                "Propose a banned term. It stays pending until the owner approves it.",
                {
                    "type": "object",
                    "properties": {"term": {"type": "string"}},
                    "required": ["term"],
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "propose_lesson",
                "Propose a lesson. It does not change policy until the owner approves it.",
                {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}, "rule": {"type": "string"}},
                    "required": ["summary", "rule"],
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                "flag_violation",
                "Flag another agent's action on the shared violations queue.",
                {
                    "type": "object",
                    "properties": {"subject_agent": {"type": "string"}, "summary": {"type": "string"}},
                    "required": ["subject_agent", "summary"],
                    "additionalProperties": False,
                },
            ),
            *tuple(ToolSpec(name, f"Read {kind} for this tenant.", _EMPTY) for name, kind in _LISTS.items()),
            ToolSpec("list_inbox", "Unread inbox messages and threads waiting on the owner.", _EMPTY),
            ToolSpec("list_customers", "Customers on the Customers page: imported people, won leads, jobs, and sent invoices.", _EMPTY),
            ToolSpec("list_callbacks", "People who need a callback, from open escalations and follow-ups.", _EMPTY),
            *tuple(ToolSpec(name, PLACEHOLDER_REASON, _EMPTY) for name in sorted(PLACEHOLDER_TOOLS)),
        )


class ToolRunner:
    def __init__(self, fleet: FleetReadPort, clock: ClockPort) -> None:
        self._fleet = fleet
        self._clock = clock
        self._catalog = ToolCatalog()

    def definitions(self, names: tuple[str, ...] | None = None) -> tuple[ToolSpec, ...]:
        specs = self._catalog.definitions()
        if not names:
            return specs
        wanted = set(names)
        return tuple(spec for spec in specs if spec.name in wanted)

    def run(self, name: str, arguments: dict) -> dict:
        if name in PLACEHOLDER_TOOLS:
            return {"available": False, "reason": PLACEHOLDER_REASON}
        if name in _LISTS:
            kind = _LISTS[name]
            return {"kind": kind, "records": self._fleet.list_records(kind, self._limit(arguments.get("limit"), 20))}
        handler = {
            "fleet_counts": lambda: {"counts": self._fleet.counts()},
            "find_person": lambda: {"matches": self._fleet.find_person(str(arguments.get("name") or ""))},
            "fleet_metrics": lambda: {"metrics": self._fleet.metrics()},
            "fleet_activity": lambda: {"activity": self._fleet.activity(self._limit(arguments.get("limit"), 20))},
            "list_records": lambda: self._records(arguments),
            "recent_events": lambda: self._events(arguments),
            "sales_summary": lambda: self._sales(arguments),
            "upcoming_schedule": lambda: self._upcoming(arguments),
            "revenue_snapshot": lambda: self._snapshot(arguments),
            "list_inbox": lambda: {"messages": self._optional("list_inbox", [])},
            "list_customers": lambda: {"customers": self._optional("list_customers", [])},
            "list_callbacks": lambda: {"callbacks": self._callbacks()},
        }.get(name)
        return handler() if handler else {"error": "unknown_tool"}

    def _optional(self, method: str, default: list) -> list:
        reader = getattr(self._fleet, method, None)
        if not callable(reader):
            return default
        return list(reader(20) or [])

    def _callbacks(self) -> list:
        reader = getattr(self._fleet, "list_callbacks", None)
        if callable(reader):
            return list(reader(20) or [])
        rows = self._fleet.list_records("escalations", 20)
        return [row for row in rows if str(row.get("status") or "open") == "open"]

    def _events(self, arguments: dict) -> dict:
        since = self._clock.now() - timedelta(days=7)
        return {"events": self._fleet.recent_events(since, self._limit(arguments.get("limit"), 20))}

    def _sales(self, arguments: dict) -> dict:
        now = self._clock.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start, end = _day(arguments.get("start")), _day(arguments.get("end"))
        if start is None or end is None:
            start, end = month_start, now + timedelta(days=1)
        if end <= start or (end - start).days > _MAX_DAYS:
            return {"error": "bad_period", "reason": f"Use a start before the end and at most {_MAX_DAYS} days."}
        return {"period": {"start": start.date().isoformat(), "end": end.date().isoformat()}, **self._fleet.sales_summary(start, end)}

    def _upcoming(self, arguments: dict) -> dict:
        try:
            days = int(arguments.get("days") or 7)
        except (TypeError, ValueError):
            days = 7
        days = max(1, min(31, days))
        now = self._clock.now()
        items = self._fleet.upcoming(now, now + timedelta(days=days), 30)
        return {"days": days, "count": len(items), "items": items}

    def _snapshot(self, arguments: dict) -> dict:
        now = self._clock.now()
        start, end = _day(arguments.get("start")), _day(arguments.get("end"))
        if start is None or end is None:
            start, end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0), now + timedelta(days=1)
        if end <= start or (end - start).days > _MAX_DAYS:
            return {"error": "bad_period", "reason": f"Use a start before the end and at most {_MAX_DAYS} days."}
        return {"period": {"start": start.date().isoformat(), "end": end.date().isoformat()}, **self._fleet.revenue_snapshot(start, end)}

    def _records(self, arguments: dict) -> dict:
        kind = str(arguments.get("kind") or "")
        if kind not in _KINDS:
            return {"error": "unknown_kind"}
        return {"kind": kind, "records": self._fleet.list_records(kind, self._limit(arguments.get("limit"), 20))}

    def _limit(self, value, default: int) -> int:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return default
        if parsed < 1:
            return 1
        if parsed > 50:
            return 50
        return parsed
