"""One streaming model call per caller turn, plus one follow-up after a tool result."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from northcrest_ports.voice_cascade import LlmEvent, LlmMessage, LlmPort, LlmToolCall, LlmTurnRequest

from northcrest_sales.receptionist.extract import apply_speech
from northcrest_sales.receptionist.label import (
    LABEL_INSTRUCTION,
    PersonLabel,
    speakable_chunk,
    speech_contains_label,
    split_spoken_and_label,
)
from northcrest_sales.receptionist.ordinary import asks_for_person, ordinary_turn
from northcrest_sales.receptionist.repeat import collapse_repeat
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.stream import SentenceStream
from northcrest_sales.receptionist.tools import tools_for
from northcrest_sales.receptionist.transfer import CALLBACK_LINE, EMERGENCY_FOLLOW_UP_LINE, FOLLOW_UP_LINE, HOLD_LINE
from northcrest_sales.receptionist.verifier import DecisionKind, VerifierDecision

MAX_MODEL_CALLS = 2
_LOG = logging.getLogger("northcrest.receptionist.label")


@dataclass
class CallTiming:
    first_token_ms: float | None = None
    first_sentence_ms: float | None = None


@dataclass
class TurnTiming:
    first_token_ms: float | None = None
    first_sentence_ms: float | None = None
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    calls: list[CallTiming] = field(default_factory=list)


@dataclass
class SpokenTurn:
    text: str
    raw_text: str = ""
    tool_name: str = ""
    tool_call_id: str = ""
    tool_arguments: dict = field(default_factory=dict)
    timing: TurnTiming = field(default_factory=TurnTiming)
    blocked_claim: str = ""
    code_only: str = ""
    error: str = ""
    tool_result: dict = field(default_factory=dict)
    doubled: bool = False
    handed_sentences: tuple[str, ...] = ()
    label_valid: bool = False
    label_needs_person: bool = False
    label_spoken: bool = False


class ReceptionistTurn:
    """Sends only the current state's instructions and tools."""

    def __init__(self, llm: LlmPort, *, ask_label: bool = True) -> None:
        self._llm = llm
        self._ask_label = ask_label

    def run(self, session: CallSession, caller_text: str, history: list[LlmMessage] | None = None) -> SpokenTurn:
        started = time.perf_counter()
        session.tools_called_this_turn = ()
        session.person_label = None
        apply_speech(session.slots, caller_text)
        decision = session.hear(caller_text)
        if decision.emergency:
            return SpokenTurn(
                text=decision.speak,
                raw_text=decision.speak,
                code_only="emergency",
                tool_result=_plan_result(session),
            )
        if decision.transfer:
            return SpokenTurn(
                text=decision.speak,
                raw_text=decision.speak,
                code_only="transfer",
                tool_result=_plan_result(session),
            )
        if decision.facts:
            return SpokenTurn(text=decision.speak, raw_text=decision.speak, code_only="facts")
        needed = session.verify_no_tool(caller_text)
        if needed.kind is DecisionKind.REQUIRE and needed.action == "transfer_to_human":
            return _start_required_transfer(session, needed)
        if needed.kind is DecisionKind.REQUIRE and needed.action == "take_message":
            return _take_required_message(session, needed)
        request = self._request(session, caller_text, history or [], (), ())
        session.start_person_match(caller_text)
        first = self._stream(request, started, session)
        session.finish_person_match()
        return self._finish_model_turn(session, caller_text, history or [], first, started)

    def _finish_model_turn(
        self,
        session: CallSession,
        caller_text: str,
        history: list[LlmMessage],
        first: SpokenTurn,
        started: float,
    ) -> SpokenTurn:
        """Finish one model turn after the label, a tool call, or a spoken reply.

        Args:
            session: The current call.
            caller_text: The latest caller utterance.
            history: Earlier messages.
            first: The first model result.
            started: Turn start time.

        Returns:
            The spoken turn after label, tool, or reply checks.
        """
        if self._ask_label:
            labelled = self._after_label(session, caller_text, first)
            if labelled is not None:
                return labelled
        if first.tool_name:
            return self._after_tool(session, caller_text, history, first, started)
        return self._after_reply(session, caller_text, first)

    def _after_tool(
        self,
        session: CallSession,
        caller_text: str,
        history: list[LlmMessage],
        first: SpokenTurn,
        started: float,
    ) -> SpokenTurn:
        decision = session.verify_tool(first.tool_name, first.tool_arguments, caller_text)
        call = LlmToolCall(id=first.tool_call_id or "call_1", name=first.tool_name, arguments=first.tool_arguments)
        early = _blocked_turn(session, first, call, decision)
        if early is not None:
            return early
        result = _execute(session, first, call, decision)
        spoken_transfer = _transfer_turn(first, call, result, decision)
        if spoken_transfer is not None:
            return spoken_transfer
        if session.transfer.tool_failures >= 2:
            plan = session.begin_transfer("repeated tool failures", session.human_summary())
            return SpokenTurn(text=plan.speak, raw_text=plan.speak, code_only="transfer", tool_result=plan.tool_result())
        follow = self._request(session, caller_text, history, (result,), (call,))
        spoken = self._stream(follow, started, session)
        spoken.tool_name = first.tool_name
        spoken.tool_call_id = call.id
        spoken.tool_arguments = first.tool_arguments
        spoken.tool_result = result
        spoken.timing.model_calls = first.timing.model_calls + spoken.timing.model_calls
        spoken.timing.input_tokens = first.timing.input_tokens + spoken.timing.input_tokens
        spoken.timing.output_tokens = first.timing.output_tokens + spoken.timing.output_tokens
        spoken.timing.calls = first.timing.calls + spoken.timing.calls
        if spoken.timing.first_token_ms is None:
            spoken.timing.first_token_ms = first.timing.first_token_ms
        if spoken.timing.first_sentence_ms is None:
            spoken.timing.first_sentence_ms = first.timing.first_sentence_ms
        return self._guard(session, spoken)

    def _request(
        self,
        session: CallSession,
        caller_text: str,
        history: list[LlmMessage],
        tool_results: tuple[dict, ...],
        tool_calls: tuple[LlmToolCall, ...],
    ) -> LlmTurnRequest:
        spec = session.machine.spec()
        messages = tuple(history) + (LlmMessage(role="user", content=caller_text),)
        return LlmTurnRequest(
            instructions=f"{spec.instructions} {LABEL_INSTRUCTION}" if self._ask_label else spec.instructions,
            messages=messages,
            tools=tools_for(spec.allowed_tools, booking_enabled=session.booking_enabled),
            tool_results=tool_results,
            tool_calls=tool_calls,
        )

    def _stream(self, request: LlmTurnRequest, turn_started: float, session: CallSession) -> SpokenTurn:
        call_started = time.perf_counter()
        raw = ""
        tool_name = ""
        tool_call_id = ""
        tool_arguments: dict = {}
        timing = TurnTiming(model_calls=1)
        call_timing = CallTiming()
        sentences = SentenceStream()
        pending = ""
        for event in self._llm.stream_turn(request):
            raw, tool_name, tool_call_id, tool_arguments = _apply(event, raw, tool_name, tool_call_id, tool_arguments)
            if event.kind == "text":
                spoken_piece, pending = speakable_chunk(event.text, pending)
                if spoken_piece:
                    sentences.feed(spoken_piece)
            _mark(timing, turn_started, raw)
            _mark_call(call_timing, call_started, raw)
            if event.kind == "usage":
                timing.input_tokens += event.input_tokens
                timing.output_tokens += event.output_tokens
        sentences.finish()
        timing.calls = [call_timing]
        spoken_text, label = split_spoken_and_label(raw)
        if self._ask_label:
            _note_label(label)
        handed = tuple(sentence for sentence in sentences.handed if not speech_contains_label(sentence))
        collapsed = " ".join(handed).strip()
        return SpokenTurn(
            text=collapsed or spoken_text,
            raw_text=raw.strip(),
            label_valid=label.valid,
            label_needs_person=label.needs_person if label.valid else False,
            label_spoken=speech_contains_label(spoken_text),
            tool_name=tool_name,
            tool_call_id=tool_call_id,
            tool_arguments=tool_arguments,
            timing=timing,
            doubled=bool(sentences.dropped) or raw.strip() != collapse_repeat(raw.strip()),
            handed_sentences=handed,
        )

    def _after_label(self, session: CallSession, caller_text: str, spoken: SpokenTurn) -> SpokenTurn | None:
        """Apply a valid person label after the same model call.

        Args:
            session: The current call.
            caller_text: The latest caller utterance.
            spoken: The model turn, including the unspoken label.

        Returns:
            A transfer or message turn when the label requires a person.
            None when the label is missing, malformed, or does not need a person.
        """
        _spoken, label = split_spoken_and_label(spoken.raw_text)
        session.person_label = label
        if label.valid and label.needs_person and ordinary_turn(caller_text, session.published_fee) and not asks_for_person(caller_text):
            _LOG.info("receptionist label The person label was ignored because the caller asked for a visit, a settings fact, or a message.")
            return None
        if not label.valid or not label.needs_person:
            return None
        checked = session.verify_no_tool(caller_text)
        if checked.kind is DecisionKind.REQUIRE and checked.action == "transfer_to_human":
            started = _start_required_transfer(session, checked)
            started.timing = spoken.timing
            started.label_valid = True
            started.label_needs_person = True
            return started
        if checked.kind is DecisionKind.REQUIRE and checked.action == "take_message":
            taken = _take_required_message(session, checked)
            taken.timing = spoken.timing
            return taken
        return None

    def _after_reply(self, session: CallSession, caller_text: str, spoken: SpokenTurn) -> SpokenTurn:
        """Check a spoken reply for a promised transfer or an unsupported claim.

        Args:
            session: The current call.
            caller_text: The latest caller utterance.
            spoken: The model reply with no tool call.

        Returns:
            A transfer turn, a blocked safe line, or the guarded reply.
        """
        checked = session.verify_reply(caller_text, spoken.text, spoken.tool_result)
        if checked.kind is DecisionKind.REQUIRE and checked.action == "transfer_to_human":
            started = _start_required_transfer(session, checked)
            started.timing = spoken.timing
            return started
        if checked.kind is DecisionKind.REQUIRE and checked.action == "take_message":
            taken = _take_required_message(session, checked)
            taken.timing = spoken.timing
            return taken
        if checked.kind is DecisionKind.BLOCK and checked.speak:
            spoken.blocked_claim = checked.speak
            spoken.text = checked.speak
            return spoken
        return self._guard(session, spoken)

    def _guard(self, session: CallSession, spoken: SpokenTurn) -> SpokenTurn:
        results = [spoken.tool_result] if spoken.tool_result else []
        checked = session.guard_reply(spoken.text, results)
        spoken.blocked_claim = checked.blocked_claim
        spoken.text = checked.speak or spoken.text
        return spoken


def _blocked_turn(
    session: CallSession,
    first: SpokenTurn,
    call: LlmToolCall,
    decision: VerifierDecision,
) -> SpokenTurn | None:
    """Speak the required next step when the verifier refuses a tool.

    Args:
        session: The current call.
        first: The model turn that proposed the tool.
        call: The proposed tool call.
        decision: The verifier decision. The operator message is not spoken.

    Returns:
        A spoken turn for a required ask or transfer, or None when the tool may continue.
    """
    result = {"id": call.id, "name": first.tool_name, "ok": False, "reason": decision.reason_code}
    if decision.kind is DecisionKind.REQUIRE and decision.action == "transfer_to_human":
        started = _start_required_transfer(session, decision)
        started.tool_result = {**result, **started.tool_result}
        return started
    if decision.kind is DecisionKind.REQUIRE and decision.action == "take_message":
        taken = _take_required_message(session, decision)
        taken.tool_result = {**result, **taken.tool_result}
        return taken
    if decision.kind is DecisionKind.REQUIRE:
        return SpokenTurn(
            text=decision.speak,
            raw_text=decision.speak,
            tool_name=first.tool_name,
            tool_call_id=call.id,
            tool_arguments=first.tool_arguments,
            tool_result=result,
            timing=first.timing,
            code_only="ask",
        )
    return None


def _execute(session: CallSession, first: SpokenTurn, call: LlmToolCall, decision: VerifierDecision) -> dict:
    """Run an allowed tool, or record a hard block as a tool failure.

    Args:
        session: The current call.
        first: The model turn that proposed the tool.
        call: The proposed tool call.
        decision: The verifier decision.

    Returns:
        The tool result passed to the one allowed follow-up model call.
    """
    result = {"id": call.id, "name": first.tool_name, "ok": decision.allowed, "reason": decision.reason_code}
    if not decision.allowed:
        session.transfer.note_tool_failure()
        result.update({"status": "unknown", "found": False})
        return result
    arguments = dict(first.tool_arguments)
    if first.tool_name == "transfer_to_human":
        arguments["reason"] = decision.transfer_reason or arguments.get("reason") or "model asked"
        arguments["summary"] = decision.transfer_summary or arguments.get("summary") or session.human_summary()
    tool_out = session.run_tool(first.tool_name, arguments)
    result.update(tool_out)
    if tool_out.get("ok") is False:
        session.transfer.note_tool_failure()
    return result


def _transfer_turn(
    first: SpokenTurn,
    call: LlmToolCall,
    result: dict,
    decision: VerifierDecision,
) -> SpokenTurn | None:
    """Speak the transfer line after an allowed transfer tool.

    Args:
        first: The model turn that proposed the transfer.
        call: The proposed transfer call.
        result: The transfer tool result.
        decision: The verifier decision.

    Returns:
        The spoken transfer turn, or None when this was not an allowed transfer.
    """
    if first.tool_name != "transfer_to_human" or not decision.allowed:
        return None
    plan_speak = _transfer_speak(result)
    return SpokenTurn(
        text=plan_speak,
        raw_text=plan_speak,
        tool_name=first.tool_name,
        tool_call_id=call.id,
        tool_arguments=first.tool_arguments,
        tool_result=result,
        timing=first.timing,
        code_only="transfer",
    )


def _start_required_transfer(session: CallSession, decision: VerifierDecision) -> SpokenTurn:
    """Start a required transfer with the verified reason and summary.

    Args:
        session: The current call.
        decision: The verifier decision that requires transfer_to_human.

    Returns:
        The spoken transfer or unanswered-callback turn.
    """
    reason = decision.transfer_reason or decision.reason_code
    summary = decision.transfer_summary or session.human_summary(reason)
    plan = session.begin_transfer(reason, summary)
    return SpokenTurn(text=plan.speak, raw_text=plan.speak, code_only="transfer", tool_result=plan.tool_result())


def _take_required_message(session: CallSession, decision: VerifierDecision) -> SpokenTurn:
    """Take a callback message after an unanswered transfer.

    Args:
        session: The current call.
        decision: The verifier decision that requires take_message.

    Returns:
        The spoken callback line. This does not start another transfer.
    """
    reason = decision.transfer_reason or decision.reason_code
    summary = decision.transfer_summary or session.human_summary(reason)
    callback = session.slots.get("callback_phone") if session.slots.filled("callback_phone") else ""
    plan = session.last_transfer_plan
    if plan is not None and (plan.saved or plan.needs_follow_up):
        speak = plan.speak or decision.speak
        return SpokenTurn(text=speak, raw_text=speak, code_only="message", tool_result=plan.tool_result())
    saved = session.transfer_port.take_message(reason, summary, callback)
    speak = decision.speak or "Nobody is free to take the call. I can take a message."
    if not (isinstance(saved, dict) and saved.get("saved")):
        speak = EMERGENCY_FOLLOW_UP_LINE if session.emergency_active else FOLLOW_UP_LINE
        session.needs_follow_up = True
    return SpokenTurn(text=speak, raw_text=speak, code_only="message", tool_result=saved if isinstance(saved, dict) else {})


def _transfer_speak(result: dict) -> str:
    """Speak the hold line first, then the honest unanswered outcome.

    Args:
        result: The structured transfer tool result.

    Returns:
        The hold line when a person accepted. After a failed dial, the hold line
        plus the saved-callback line or the follow-up line when the save failed.
    """
    if result.get("answered"):
        return HOLD_LINE
    if result.get("saved"):
        return f"{HOLD_LINE} {CALLBACK_LINE}"
    return f"{HOLD_LINE} {FOLLOW_UP_LINE}"


def _plan_result(session: CallSession) -> dict:
    """Return the last transfer result for this call, if any.

    Args:
        session: The current call.

    Returns:
        The structured transfer result, or an empty dict when none ran.
    """
    plan = session.last_transfer_plan
    if plan is None:
        return {}
    return plan.tool_result()


def _apply(
    event: LlmEvent,
    text: str,
    tool_name: str,
    tool_call_id: str,
    tool_arguments: dict,
) -> tuple[str, str, str, dict]:
    if event.kind == "text":
        return text + event.text, tool_name, tool_call_id, tool_arguments
    if event.kind == "tool_calls" and event.tool_calls:
        call = event.tool_calls[0]
        return text, call.name, call.id, dict(call.arguments)
    return text, tool_name, tool_call_id, tool_arguments


def _mark(timing: TurnTiming, started: float, text: str) -> None:
    elapsed = (time.perf_counter() - started) * 1000
    if timing.first_token_ms is None and text:
        timing.first_token_ms = elapsed
    if timing.first_sentence_ms is None and _has_sentence(text):
        timing.first_sentence_ms = elapsed


def _mark_call(timing: CallTiming, started: float, text: str) -> None:
    elapsed = (time.perf_counter() - started) * 1000
    if timing.first_token_ms is None and text:
        timing.first_token_ms = elapsed
    if timing.first_sentence_ms is None and _has_sentence(text):
        timing.first_sentence_ms = elapsed


def _has_sentence(text: str) -> bool:
    return any(mark in text for mark in ".?!")


def _note_label(label: PersonLabel) -> None:
    """Log a missing or malformed label so a silent miss cannot hide.

    Args:
        label: The parsed person label.

    Returns:
        None. A valid label is not logged here.
    """
    if label.valid:
        return
    _LOG.info("receptionist label %s", label.message)
