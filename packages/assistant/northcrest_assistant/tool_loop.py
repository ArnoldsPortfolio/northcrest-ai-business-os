"""Lets the model look things up in the middle of an answer, and save things through the write tools."""

import json
import logging
from collections.abc import Callable, Iterator, Sequence
from typing import Protocol

from northcrest_assistant import desk_intake, permissions
from northcrest_assistant.intent import quote_is_unrequested
from northcrest_assistant.prompt_fill import fill_arguments, last_user_text
from northcrest_assistant.request_plan import planned_arguments, requested_reads, requested_writes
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
    "list_inbox",
    "list_customers",
    "list_callbacks",
    "operations_inventory",
    "marketing_ads",
    "finance_expenses",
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
    "list_inbox": "Checking inbox",
    "list_customers": "Checking customers",
    "list_callbacks": "Checking callbacks",
    "operations_inventory": "Checking inventory",
    "marketing_ads": "Checking ad spend",
    "finance_expenses": "Checking expenses",
}
MAX_ROUNDS = 7
MAX_IDENTICAL = 1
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
        invoice_confirmed: bool = False,
        gate: Callable[[str, dict], dict | None] | None = None,
    ) -> None:
        self._gate = gate
        self._earlier = earlier
        self._runner = runner
        self._tokens = tokens
        self._audit = audit
        self._role = role
        self._invoice_confirmed = invoice_confirmed
        self._writers = {tool.spec.name: tool for tool in writers}
        self._made: dict[str, int] = {}
        self._seen: dict[str, int] = {}
        self._cached: dict[str, str] = {}
        self.ran: list[dict] = []
        self.pending_confirm: dict | None = None
        self._user_text = ""
        self._by_name: dict[str, int] = {}

    def run(self, messages: list[dict]) -> Iterator[str | dict]:
        tools = self._tools()
        convo = list(messages)
        self._user_text = last_user_text(convo)
        yield from self._ensure(convo, requested_reads(self._user_text), reads=True)
        yield from self._ensure(convo, requested_writes(self._user_text), reads=False)
        for round_no in range(MAX_ROUNDS):
            calls: list[dict] = []
            planned: list[str] = []
            offered = tools if round_no < MAX_ROUNDS - 1 else []
            for kind, value in self._tokens.stream_with_tools(convo, offered):
                if kind == "text":
                    planned.append(str(value))
                elif kind == "calls":
                    calls = list(value)  # type: ignore[call-overload]
            if not calls:
                yield from planned
                return
            if "".join(planned).strip():
                yield {"id": f"plan-{round_no}", "tool": "plan", "label": "Working through the request", "state": "done"}
            convo.append({"role": "assistant", "content": None, "tool_calls": [_wire(call) for call in calls]})
            for call in calls:
                result = yield from self._one(call)
                convo.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        yield from self._ensure(convo, requested_writes(self._user_text), reads=False)

    def _ensure(self, convo: list[dict], names: list[str], reads: bool) -> Iterator[dict]:
        missing = [name for name in names if self._needs(name, reads)]
        if not missing:
            return
        calls = []
        for name in missing:
            arguments = {} if reads else planned_arguments(name, self._user_text)
            if not reads and not self._ready(name, arguments):
                continue
            calls.append({"id": f"need-{name}", "name": name, "arguments": json.dumps(arguments)})
        if not calls:
            return
        convo.append({"role": "assistant", "content": None, "tool_calls": [_wire(call) for call in calls]})
        for call in calls:
            result = yield from self._one(call)
            convo.append({"role": "tool", "tool_call_id": call["id"], "content": result})

    def _needs(self, name: str, reads: bool) -> bool:
        if self._by_name.get(name, 0):
            return False
        if reads:
            return name in READ_ONLY
        return name in self._writers

    def _ready(self, name: str, arguments: dict) -> bool:
        if name == "create_lead":
            return bool(str(arguments.get("name") or "").strip())
        if name == "create_task":
            return bool(str(arguments.get("title") or "").strip())
        if name == "schedule_meeting":
            return bool(str(arguments.get("title") or "").strip() and str(arguments.get("starts_at") or "").strip())
        if name == "create_invoice":
            return bool(str(arguments.get("customer") or "").strip() and arguments.get("total") not in (None, ""))
        if name == "create_quote":
            return bool(str(arguments.get("title") or arguments.get("customer") or "").strip())
        return True

    def _tools(self) -> list[dict]:
        specs = [*self._runner.definitions(READ_ONLY), *(tool.spec for tool in self._writers.values())]
        return [{"type": "function", "function": {"name": s.name, "description": s.description, "parameters": s.parameters}} for s in specs]

    def _write(self, tool: WriteTool, arguments: dict) -> tuple[str, str]:
        """A save. A bad detail goes back to the model as a reason, so it can ask the owner again. Each tool has a per-turn limit."""
        name = tool.spec.name
        no = permissions.refusal(name, self._role)
        if no:
            self._log(name, arguments, "rejected", {}, no, blocked=True)
            return "failed", json.dumps({"error": no, "explain": no})
        if self._made.get(name, 0) >= tool.limit:
            return "failed", json.dumps({"error": "That was already saved in this turn."})
        if name == "create_quote" and quote_is_unrequested(self._user_text):
            reason = "The owner asked for a follow-up task, not a quote. Do not draft a quote."
            self._log(name, arguments, "rejected", {}, reason, blocked=True)
            return "failed", json.dumps({"error": reason, "explain": reason})
        held = self._hold(name, arguments)
        if held is not None:
            return held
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

    def _hold(self, name: str, arguments: dict) -> tuple[str, str] | None:
        if name == "create_invoice" and not self._invoice_confirmed:
            return self._hold_invoice(arguments)
        return self._held(name, arguments)

    def _held(self, name: str, arguments: dict) -> tuple[str, str] | None:
        """A planned action that needs a person's yes is parked in Approvals. Nothing is saved yet."""
        pending = self._gate(name, arguments) if self._gate is not None else None
        if pending is None:
            return None
        self._log(name, arguments, "awaiting_approval", pending, "")
        return "done", as_json(pending)

    def _hold_invoice(self, arguments: dict) -> tuple[str, str]:
        """Validate the draft, then wait for Yes. Nothing is written yet."""
        fields, reason = desk_intake.clean_invoice(arguments)
        if reason:
            self._log("create_invoice", arguments, "failed", {}, reason)
            return "failed", json.dumps({"error": reason})
        customer = ""
        raw_customer = fields.get("customer") or {}
        if isinstance(raw_customer, dict):
            customer = str(raw_customer.get("name") or "")
        email = ""
        if isinstance(raw_customer, dict):
            email = str(raw_customer.get("email") or arguments.get("email") or "")
        pending = {
            "pending_confirmation": True,
            "saved": False,
            "customer": customer,
            "email": email,
            "description": str(arguments.get("description") or ""),
            "total": str(fields.get("total") or ""),
            "note": "The draft invoice is waiting for a Yes. It is not saved yet.",
        }
        self.pending_confirm = {"tool": "create_invoice", "arguments": arguments, "fields": fields, **pending}
        self._log("create_invoice", arguments, "awaiting_approval", pending, "")
        return "done", as_json(pending)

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
        key = name
        try:
            arguments = json.loads(call.get("arguments") or "{}")
            arguments = arguments if isinstance(arguments, dict) else {}
            arguments = fill_arguments(name, arguments, self._user_text)
            if name in {"schedule_meeting", "create_task"}:
                planned = planned_arguments(name, self._user_text)
                for field in ("starts_at", "due_at", "title", "duration_minutes"):
                    if not arguments.get(field) and planned.get(field):
                        arguments[field] = planned[field]
            key = name if name in READ_ONLY or name == "create_quote" else _call_key(name, arguments)
        except Exception:
            arguments = {}
        repeat = self._repeat_call(name, key)
        if not repeat:
            yield {"id": call["id"], "tool": name, "label": label, "state": "active"}
        try:
            state, text = self._execute(name, writer, arguments, key)
        except Exception:
            logger.exception("chat tool failed: %s", name)
            state, text = "failed", json.dumps({"error": "That did not work."})
        self._cached[key] = text
        self._cached[name] = text
        if not repeat:
            self.ran.append({"tool": name, "state": state, "result": text})
            yield {"id": call["id"], "tool": name, "label": label, "state": state}
        return text

    def _repeat_call(self, name: str, key: str) -> bool:
        if name in READ_ONLY or name == "create_quote":
            return self._by_name.get(name, 0) >= 1
        return self._seen.get(key, 0) >= MAX_IDENTICAL

    def _execute(self, name: str, writer: WriteTool | None, arguments: dict, key: str) -> tuple[str, str]:
        cap = 1 if name in READ_ONLY or name in {"create_quote", "create_invoice", "create_lead"} else MAX_IDENTICAL
        seen = self._by_name.get(name, 0) if name in READ_ONLY or name == "create_quote" else self._seen.get(key, 0)
        if seen >= cap:
            cached = self._cached.get(key) or self._cached.get(name) or json.dumps({"note": "Already checked this turn. Use the earlier result."})
            return "done", cached
        self._seen[key] = self._seen.get(key, 0) + 1
        self._by_name[name] = self._by_name.get(name, 0) + 1
        if writer is not None:
            return self._write(writer, arguments)
        if name in READ_ONLY:
            output = self._runner.run(name, arguments)
            return "done", json.dumps(output, default=str)[:_RESULT_LIMIT]
        reason = permissions.refusal(name, self._role)
        if reason:
            return "failed", json.dumps({"error": reason, "explain": reason})
        raise ValueError("tool is not allowed in chat")


def _call_key(name: str, arguments: dict) -> str:
    return json.dumps({"tool": name, "args": arguments}, sort_keys=True, default=str)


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
