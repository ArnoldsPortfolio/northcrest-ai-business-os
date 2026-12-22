"""One streaming model call per caller turn, plus one follow-up after a tool result."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from northcrest_ports.voice_cascade import LlmEvent, LlmMessage, LlmPort, LlmTurnRequest

from northcrest_sales.receptionist.extract import slots_from_speech
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.tools import tools_for

MAX_MODEL_CALLS = 2


@dataclass
class TurnTiming:
    first_token_ms: float | None = None
    first_sentence_ms: float | None = None
    model_calls: int = 0


@dataclass
class SpokenTurn:
    text: str
    tool_name: str = ""
    tool_arguments: dict = field(default_factory=dict)
    timing: TurnTiming = field(default_factory=TurnTiming)
    blocked_claim: str = ""


class ReceptionistTurn:
    """Sends only the current state's instructions and tools."""

    def __init__(self, llm: LlmPort) -> None:
        self._llm = llm

    def run(self, session: CallSession, caller_text: str, history: list[LlmMessage] | None = None) -> SpokenTurn:
        session.slots.apply(slots_from_speech(caller_text))
        decision = session.hear(caller_text)
        if decision.emergency or decision.transfer:
            return SpokenTurn(text=decision.speak)
        request = self._request(session, caller_text, history or [], ())
        first = self._stream(request)
        if first.tool_name:
            return self._after_tool(session, caller_text, history or [], first)
        return self._guard(session, first)

    def _after_tool(self, session: CallSession, caller_text: str, history: list[LlmMessage], first: SpokenTurn) -> SpokenTurn:
        reason = session.allow_tool(first.tool_name, first.tool_arguments)
        result = {"id": "call_1", "name": first.tool_name, "ok": reason == "", "reason": reason}
        follow = self._request(session, caller_text, history, (result,))
        spoken = self._stream(follow)
        spoken.tool_name = first.tool_name
        spoken.tool_arguments = first.tool_arguments
        spoken.timing.model_calls = first.timing.model_calls + spoken.timing.model_calls
        if spoken.timing.first_token_ms is None:
            spoken.timing.first_token_ms = first.timing.first_token_ms
        return self._guard(session, spoken)

    def _request(
        self,
        session: CallSession,
        caller_text: str,
        history: list[LlmMessage],
        tool_results: tuple[dict, ...],
    ) -> LlmTurnRequest:
        spec = session.machine.spec()
        messages = tuple(history) + (LlmMessage(role="user", content=caller_text),)
        return LlmTurnRequest(
            instructions=spec.instructions,
            messages=messages,
            tools=tools_for(spec.allowed_tools),
            tool_results=tool_results,
        )

    def _stream(self, request: LlmTurnRequest) -> SpokenTurn:
        started = time.perf_counter()
        text = ""
        tool_name = ""
        tool_arguments: dict = {}
        timing = TurnTiming(model_calls=1)
        for event in self._llm.stream_turn(request):
            text, tool_name, tool_arguments = _apply(event, text, tool_name, tool_arguments)
            _mark(timing, started, text)
        return SpokenTurn(text=text.strip(), tool_name=tool_name, tool_arguments=tool_arguments, timing=timing)

    def _guard(self, session: CallSession, spoken: SpokenTurn) -> SpokenTurn:
        checked = session.guard_reply(spoken.text)
        spoken.blocked_claim = checked.blocked_claim
        spoken.text = checked.speak or spoken.text
        return spoken


def _apply(event: LlmEvent, text: str, tool_name: str, tool_arguments: dict) -> tuple[str, str, dict]:
    if event.kind == "text":
        return text + event.text, tool_name, tool_arguments
    if event.kind == "tool_calls" and event.tool_calls:
        call = event.tool_calls[0]
        return text, call.name, dict(call.arguments)
    return text, tool_name, tool_arguments


def _mark(timing: TurnTiming, started: float, text: str) -> None:
    elapsed = (time.perf_counter() - started) * 1000
    if timing.first_token_ms is None and text:
        timing.first_token_ms = elapsed
    if timing.first_sentence_ms is None and _has_sentence(text):
        timing.first_sentence_ms = elapsed


def _has_sentence(text: str) -> bool:
    return any(mark in text for mark in ".?!")
