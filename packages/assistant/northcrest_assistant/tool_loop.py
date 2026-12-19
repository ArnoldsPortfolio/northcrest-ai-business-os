"""Lets the model look things up in the middle of an answer, and save things through the write tools."""

import json
import logging
from collections.abc import Callable, Iterator, Sequence
from typing import Protocol

from northcrest_assistant import permissions
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import Rejected, WriteTool, as_json

logger = logging.getLogger("northcrest.assistant")

READ_ONLY = (
    "fleet_counts",
    "find_person",
    "fleet_metrics",
    "fleet_activity",
    "list_records",
    "recent_events",
    "sales_summary",
    "upcoming_schedule",
    "revenue_snapshot",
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
    "find_person": "Looking someone up",
    "fleet_metrics": "Reading agent numbers",
    "fleet_activity": "Reading recent activity",
    "list_records": "Looking up records",
    "recent_events": "Checking recent events",
    "sales_summary": "Totaling sales",
    "upcoming_schedule": "Checking your schedule",
    "revenue_snapshot": "Checking revenue",
    "list_leads": "Checking leads",
    "list_quotes": "Checking quotes",
    "list_invoices": "Checking invoices",
    "list_appointments": "Checking appointments",
    "list_escalations": "Checking escalations",
    "list_jobs": "Checking jobs",
    "list_reviews": "Checking reviews",
    "list_payments": "Checking payments",
}
MAX_ROUNDS = 7
_RESULT_LIMIT = 6000


class ToolStreamSource(Protocol):
    def stream_with_tools(self, messages: list[dict], tools: list[dict]) -> Iterator[tuple[str, object]]: ...


class ToolLoop:
    """Streams text. When the model asks for a tool, runs it, tells the owner, and goes on."""

    def __init__(
        self,
        runner: ToolRunner,
        tokens: ToolStreamSource,
        writers: Sequence[WriteTool] = (),
        audit: Callable[[dict], None] | None = None,
        role: str = "owner",
        earlier: Callable[[str], dict | None] | None = None,
    ) -> None:
        self._earlier = earlier
        self._runner = runner
        self._tokens = tokens
        self._audit = audit
        self._role = role
        self._writers = {tool.spec.name: tool for tool in writers}
        self._made: dict[str, int] = {}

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
        specs = [*self._runner.definitions(READ_ONLY), *(tool.spec for tool in self._writers.values())]
        return [{"type": "function", "function": {"name": s.name, "description": s.description, "parameters": s.parameters}} for s in specs]

    def _write(self, tool: WriteTool, arguments: dict) -> tuple[str, str]:
        """A save. A bad detail goes back to the model as a reason, so it can ask the owner again. Each tool has a per-turn limit."""
        name = tool.spec.name
        no = permissions.refusal(name, self._role)
        if no:
            self._log(name, arguments, "rejected", {}, no, blocked=True)
            return "failed", json.dumps({"error": no})
        if self._made.get(name, 0) >= tool.limit:
            return "failed", json.dumps({"error": "That was already saved in this turn."})
        again = self._repeat(name, arguments)
        if again is not None:
            return "done", as_json(again)
        try:
            result = tool.run(arguments)
        except Rejected as exc:
            self._log(name, arguments, "failed", {}, exc.reason)
            return "failed", json.dumps({"error": exc.reason})
        except Exception:
            self._log(name, arguments, "failed", {}, "The save did not go through.")
            raise
        self._made[name] = self._made.get(name, 0) + 1
        self._log(name, arguments, "completed", result, "")
        return "done", as_json(result)

    def _repeat(self, name: str, arguments: dict) -> dict | None:
        """If the very same save went through moments ago, say so instead of saving it twice."""
        if self._earlier is None:
            return None
        try:
            found = self._earlier(permissions.idempotency_key(name, arguments))
        except Exception:
            logger.exception("repeat check failed tool=%s", name)
            return None
        return None if found is None else {**found, "duplicate": True, "note": "This was already saved a moment ago, so nothing new was added."}

    def _log(self, name: str, arguments: dict, state: str, result: dict, error: str, blocked: bool = False) -> None:
        """One ledger row per attempt. A failing ledger never stops the owner's request."""
        if self._audit is None:
            return
        policy = permissions.policy_for(name)
        subject = arguments.get("name") or arguments.get("title") or arguments.get("customer") or ""
        try:
            self._audit(
                {
                    "tool": name,
                    "level": policy.level if policy else 4,
                    "approval": "blocked" if blocked else (policy.approval if policy else "blocked"),
                    "summary": f"{LABELS.get(name) or name}: {subject}".strip(": "),
                    "args": arguments,
                    "state": state,
                    "result": result,
                    "error": error,
                    "key": permissions.idempotency_key(name, arguments),
                }
            )
        except Exception:
            logger.exception("action log write failed tool=%s", name)

    def _one(self, call: dict) -> Iterator[dict]:
        name = str(call["name"])
        writer = self._writers.get(name)
        label = writer.label if writer else LABELS.get(name, "Looking something up")
        yield {"id": call["id"], "tool": name, "label": label, "state": "active"}
        try:
            arguments = json.loads(call.get("arguments") or "{}")
            arguments = arguments if isinstance(arguments, dict) else {}
            if writer is not None:
                state, text = self._write(writer, arguments)
            elif name in READ_ONLY:
                output = self._runner.run(name, arguments)
                state, text = "done", json.dumps(output, default=str)[:_RESULT_LIMIT]
            else:
                raise ValueError("tool is not allowed in chat")
        except Exception:
            logger.exception("chat tool failed: %s", name)
            state, text = "failed", json.dumps({"error": "That did not work."})
        yield {"id": call["id"], "tool": name, "label": label, "state": state}
        return text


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
