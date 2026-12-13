"""Read-only tools. None of them send, book, price, or change settings."""

from datetime import timedelta

from northcrest_assistant.ports import ClockPort, FleetReadPort
from northcrest_assistant.schemas import ToolSpec

_KINDS = ("leads", "quotes", "invoices", "appointments", "escalations")
_EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}


class ToolCatalog:
    def definitions(self) -> tuple[ToolSpec, ...]:
        return (
            ToolSpec("fleet_counts", "Open counts for this tenant.", _EMPTY),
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
        )


class ToolRunner:
    def __init__(self, fleet: FleetReadPort, clock: ClockPort) -> None:
        self._fleet = fleet
        self._clock = clock
        self._catalog = ToolCatalog()

    def definitions(self) -> tuple[ToolSpec, ...]:
        return self._catalog.definitions()

    def run(self, name: str, arguments: dict) -> dict:
        if name == "fleet_counts":
            return {"counts": self._fleet.counts()}
        if name == "fleet_metrics":
            return {"metrics": self._fleet.metrics()}
        if name == "fleet_activity":
            return {"activity": self._fleet.activity(self._limit(arguments.get("limit"), 20))}
        if name == "list_records":
            return self._records(arguments)
        if name == "recent_events":
            since = self._clock.now() - timedelta(days=7)
            return {"events": self._fleet.recent_events(since, self._limit(arguments.get("limit"), 20))}
        return {"error": "unknown_tool"}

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
