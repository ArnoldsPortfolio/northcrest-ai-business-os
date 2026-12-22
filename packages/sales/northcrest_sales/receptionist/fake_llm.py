"""In-process LlmPort for tests and the benchmark harness. No network."""

from __future__ import annotations

import time
from collections.abc import Iterator

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest

from northcrest_sales.receptionist.structured import encode_reply


class FakeReceptionistLlm:
    """Yields a short reply. Records every request so tests can assert state isolation."""

    def __init__(self, *, delay_s: float = 0.0, script: list[list[LlmEvent]] | None = None) -> None:
        self.delay_s = delay_s
        self.script = list(script or [])
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        events = self.script.pop(0) if self.script else self._default(request)
        pending = ""
        for event in events:
            if self.delay_s:
                time.sleep(self.delay_s)
            if request.response_schema and event.kind == "text":
                pending += event.text
                continue
            if pending:
                yield LlmEvent(kind="text", text=encode_reply(pending) if not pending.lstrip().startswith("{") else pending)
                pending = ""
            yield event
        if pending:
            yield LlmEvent(kind="text", text=encode_reply(pending) if not pending.lstrip().startswith("{") else pending)
        if not any(event.kind == "usage" for event in events):
            yield LlmEvent(kind="usage", input_tokens=12, output_tokens=8)

    def _default(self, request: LlmTurnRequest) -> list[LlmEvent]:
        if request.tool_results:
            return [LlmEvent(kind="text", text="Thanks, I have that. What is the best callback number?"), LlmEvent(kind="done")]
        tool = _first_tool(request)
        if tool is not None:
            call = LlmToolCall(id="call_fake", name=tool, arguments=_fake_args(tool, request))
            return [LlmEvent(kind="tool_calls", tool_calls=(call,)), LlmEvent(kind="done")]
        return [
            LlmEvent(kind="text", text="No cooling in this heat, let's get someone out. What is going on with the system?"),
            LlmEvent(kind="done"),
        ]


def _structured_event(request: LlmTurnRequest, event: LlmEvent) -> LlmEvent:
    """Wrap plain fake speech in the structured reply when the turn asked for it.

    Args:
        request: The model request.
        event: One fake event.

    Returns:
        The same event, or a text event whose content is the structured object.
    """
    if not request.response_schema or event.kind != "text" or str(event.text).lstrip().startswith("{"):
        return event
    return LlmEvent(kind="text", text=encode_reply(event.text))


def _first_tool(request: LlmTurnRequest) -> str | None:
    names = {tool.name for tool in request.tools}
    last = request.messages[-1].content.lower() if request.messages else ""
    if "get_availability" in names:
        return "get_availability"
    if "take_message" in names and "confirm" in last:
        return "take_message"
    return None


def _fake_args(tool: str, request: LlmTurnRequest) -> dict:
    last = request.messages[-1].content if request.messages else ""
    if tool == "get_availability":
        return {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"}
    if tool == "take_message":
        return {"reason": "callback", "summary": last[:80] or "callback", "callback_number": "7025550101"}
    if tool == "transfer_to_human":
        return {"reason": "caller asked", "summary": last[:80] or "caller asked for a person"}
    return {}
