"""Lets the model look things up in the middle of an answer. Read-only tools only."""

import json
import logging
from collections.abc import Iterator
from typing import Protocol

from northcrest_assistant import calendar_intake, lead_intake
from northcrest_assistant.tools import ToolRunner

logger = logging.getLogger("northcrest.assistant")

READ_ONLY = (
    "fleet_counts",
    "fleet_metrics",
    "fleet_activity",
    "list_records",
    "recent_events",
    "sales_summary",
    "list_leads",
    "list_quotes",
    "list_invoices",
    "list_appointments",
    "list_escalations",
    "list_jobs",
    "list_reviews",
    "list_payments",
)
LABELS = {
    "fleet_counts": "Counting open work",
    "fleet_metrics": "Reading agent numbers",
    "fleet_activity": "Reading recent activity",
    "list_records": "Looking up records",
    "recent_events": "Checking recent events",
    "sales_summary": "Totaling sales",
    "list_leads": "Checking leads",
    "list_quotes": "Checking quotes",
    "list_invoices": "Checking invoices",
    "list_appointments": "Checking appointments",
    "list_escalations": "Checking escalations",
    "list_jobs": "Checking jobs",
    "list_reviews": "Checking reviews",
    "list_payments": "Checking payments",
    lead_intake.TOOL: "Adding the lead to the CRM",
    calendar_intake.TOOL: "Adding it to the calendar",
}
MAX_ROUNDS = 4
_MAX_MEETINGS = 3
_RESULT_LIMIT = 6000


class ToolStreamSource(Protocol):
    def stream_with_tools(self, messages: list[dict], tools: list[dict]) -> Iterator[tuple[str, object]]: ...


class ToolLoop:
    """Streams text. When the model asks for a tool, runs it, tells the owner, and goes on."""

    def __init__(
        self,
        runner: ToolRunner,
        tokens: ToolStreamSource,
        leads: lead_intake.LeadWriter | None = None,
        calendar: calendar_intake.CalendarWriter | None = None,
        user_id: str = "",
    ) -> None:
        self._runner = runner
        self._tokens = tokens
        self._leads = leads
        self._calendar = calendar
        self._user_id = user_id
        self._made = 0
        self._booked = 0

    def run(self, messages: list[dict]) -> Iterator[str | dict]:
        tools = self._tools()
        convo = list(messages)
        for round_no in range(MAX_ROUNDS):
            calls: list[dict] = []
            offered = tools if round_no < MAX_ROUNDS - 1 else []
            for kind, value in self._tokens.stream_with_tools(convo, offered):
                if kind == "text":
                    yield str(value)
                elif kind == "calls":
                    calls = list(value)  # type: ignore[call-overload]
            if not calls:
                return
            convo.append({"role": "assistant", "content": None, "tool_calls": [_wire(call) for call in calls]})
            for call in calls:
                result = yield from self._one(call)
                convo.append({"role": "tool", "tool_call_id": call["id"], "content": result})

    def _tools(self) -> list[dict]:
        specs = list(self._runner.definitions(READ_ONLY))
        if self._leads is not None:
            specs.append(lead_intake.SPEC)
        if self._calendar is not None:
            specs.append(calendar_intake.SPEC)
        return [{"type": "function", "function": {"name": s.name, "description": s.description, "parameters": s.parameters}} for s in specs]

    def _lead(self, arguments: dict) -> tuple[str, str]:
        """One lead per turn. A bad detail goes back to the model as a reason, so it can ask the owner again."""
        if self._made:
            return "failed", json.dumps({"error": "A lead was already created in this turn."})
        fields, reason = lead_intake.clean_lead(arguments)
        if reason:
            return "failed", json.dumps({"error": reason})
        made = self._leads.create(fields)  # type: ignore[union-attr]
        self._made += 1
        return "done", _lead_result(made)

    def _meeting(self, arguments: dict) -> tuple[str, str]:
        if self._booked >= _MAX_MEETINGS:
            return "failed", json.dumps({"error": "Enough meetings were added in this turn."})
        zone = self._calendar.zone()  # type: ignore[union-attr]
        fields, reason = calendar_intake.clean_meeting(arguments, zone)
        if reason:
            return "failed", json.dumps({"error": reason})
        saved = self._calendar.create(fields, self._user_id)  # type: ignore[union-attr]
        self._booked += 1
        when = fields["starts_at"].astimezone(calendar_intake.zone_of(zone)).strftime("%A %Y-%m-%d %H:%M")
        return "done", json.dumps({"scheduled": True, "title": fields["title"], "starts": when, "zone": zone, "id": str(saved.get("id", ""))})

    def _one(self, call: dict) -> Iterator[dict]:
        name = str(call["name"])
        label = LABELS.get(name, "Looking something up")
        yield {"id": call["id"], "tool": name, "label": label, "state": "active"}
        try:
            arguments = json.loads(call.get("arguments") or "{}")
            arguments = arguments if isinstance(arguments, dict) else {}
            if name == lead_intake.TOOL and self._leads is not None:
                state, text = self._lead(arguments)
            elif name == calendar_intake.TOOL and self._calendar is not None:
                state, text = self._meeting(arguments)
            elif name in READ_ONLY:
                output = self._runner.run(name, arguments)
                state, text = "done", json.dumps(output, default=str)[:_RESULT_LIMIT]
            else:
                raise ValueError("tool is not allowed in chat")
        except Exception:
            logger.exception("chat tool failed: %s", name)
            state, text = "failed", json.dumps({"error": "That lookup failed."})
        yield {"id": call["id"], "tool": name, "label": label, "state": state}
        return text


def _lead_result(made: dict) -> str:
    return json.dumps({"created": True, **made}, default=str)


def _wire(call: dict) -> dict:
    return {"id": call["id"], "type": "function", "function": {"name": call["name"], "arguments": call.get("arguments") or "{}"}}


class ScriptedToolTokens:
    """Test stand-in. Each round is text parts followed by any tool calls. It never calls a network."""

    def __init__(self, rounds: list) -> None:
        self.rounds = list(rounds)
        self.seen: list[list[dict]] = []

    def stream(self, messages: list[dict]) -> Iterator[str]:
        _ = messages
        return iter(())

    def stream_with_tools(self, messages: list[dict], tools: list[dict]) -> Iterator[tuple[str, object]]:
        _ = tools
        self.seen.append(list(messages))
        step = self.rounds.pop(0) if self.rounds else ("done",)
        for part in step:
            if isinstance(part, str):
                yield ("text", part)
        calls = [part for part in step if isinstance(part, dict)]
        if calls:
            yield ("calls", calls)
