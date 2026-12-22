"""In-process LlmPort for tests and the benchmark harness. No network."""

from __future__ import annotations

import time
from collections.abc import Iterator

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest


class FakeReceptionistLlm:
    """Yields a short reply. Records every request so tests can assert state isolation."""

    def __init__(self, *, delay_s: float = 0.0, script: list[list[LlmEvent]] | None = None) -> None:
        self.delay_s = delay_s
        self.script = list(script or [])
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        events = self.script.pop(0) if self.script else self._default(request)
        for event in events:
            if self.delay_s:
                time.sleep(self.delay_s)
            yield event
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


def _first_tool(request: LlmTurnRequest) -> str | None:
    names = {tool.name for tool in request.tools}
    last = request.messages[-1].content.lower() if request.messages else ""
    asked_fact = any(word in last for word in ("hour", "open", "price", "charge", "cost", "how much"))
    if "search_knowledge" in names and asked_fact:
        return "search_knowledge"
    if "check_service_area" in names and any(ch.isdigit() for ch in last):
        return "check_service_area"
    if "check_slots" in names:
        return "check_slots"
    if "capture_lead" in names and "confirm" in last:
        return "capture_lead"
    if "trigger_emergency_alert" in names:
        return "trigger_emergency_alert"
    return None


def _fake_args(tool: str, request: LlmTurnRequest) -> dict:
    last = request.messages[-1].content if request.messages else ""
    if tool == "search_knowledge":
        return {"query": last[:80] or "hours"}
    if tool == "check_service_area":
        digits = "".join(ch for ch in last if ch.isdigit())
        return {"zip_or_area": digits[:5] or "89101"}
    if tool == "capture_lead":
        return {"caller_name": "Lena Ortiz", "problem_summary": "AC not cooling"}
    return {}
