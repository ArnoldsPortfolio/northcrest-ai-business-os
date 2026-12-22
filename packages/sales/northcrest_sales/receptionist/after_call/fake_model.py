"""In-process grading model for tests and --fake. No network and no API key."""

from __future__ import annotations

import json

from northcrest_sales.receptionist.after_call.errors import (
    GraderInvalidJsonError,
    GraderRateLimitError,
    GraderTimeoutError,
)
from northcrest_sales.receptionist.after_call.facts import deterministic_finding_for_turn, expected_tool_from_state
from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    GradeCallContext,
    GraderModelRequest,
    GraderModelResponse,
    ModelTurnGrade,
    TurnVerdict,
)
from northcrest_sales.receptionist.state_machine import CallState


class FakeAfterCallGraderModel:
    """Return scripted grades, or judge turns with the same facts the live path uses."""

    def __init__(
        self,
        *,
        scripted_json: list[str] | None = None,
        timeout: bool = False,
        rate_limit: bool = False,
        invalid_json: bool = False,
        extra_turn_index: int | None = None,
    ) -> None:
        """Store fake failure modes and optional scripted answers.

        Args:
            scripted_json: Raw model answers to return in order.
            timeout: When True, every call times out.
            rate_limit: When True, every call hits a rate limit.
            invalid_json: When True, every call returns incomplete JSON.
            extra_turn_index: When set, add a grade for a turn that does not exist.
        """

        self.scripted_json = list(scripted_json or [])
        self.timeout = timeout
        self.rate_limit = rate_limit
        self.invalid_json = invalid_json
        self.extra_turn_index = extra_turn_index
        self.requests: list[GraderModelRequest] = []

    def grade_receptionist_turns(self, request: GraderModelRequest) -> GraderModelResponse:
        """Grade one request with a fake model.

        Args:
            request: Instructions and transcript data.

        Returns:
            Parsed grades for the requested turns.

        Raises:
            GraderTimeoutError: timeout was requested.
            GraderRateLimitError: rate_limit was requested.
            GraderInvalidJsonError: invalid_json was requested or a scripted answer is bad.
        """

        self.requests.append(request)
        if self.timeout:
            raise GraderTimeoutError("fake grading model timed out")
        if self.rate_limit:
            raise GraderRateLimitError("fake grading model hit a rate limit")
        if self.invalid_json:
            raise GraderInvalidJsonError("fake grading model returned incomplete JSON")
        if self.scripted_json:
            raw = self.scripted_json.pop(0)
            return _response_from_raw(raw, request.turn_indexes, self.extra_turn_index)
        return _rule_based_response(request, self.extra_turn_index)


class SequenceAfterCallGraderModel:
    """Return a planned sequence of successes or failures."""

    def __init__(self, outcomes: list[GraderModelResponse | Exception]) -> None:
        """Store the outcomes to return in order.

        Args:
            outcomes: Responses or exceptions, one per model call.
        """

        self.outcomes = list(outcomes)
        self.requests: list[GraderModelRequest] = []

    def grade_receptionist_turns(self, request: GraderModelRequest) -> GraderModelResponse:
        """Return the next planned outcome.

        Args:
            request: Instructions and transcript data.

        Returns:
            The next scripted response.

        Raises:
            Exception: The next planned failure.
            GraderInvalidJsonError: No outcomes remain.
        """

        self.requests.append(request)
        if not self.outcomes:
            raise GraderInvalidJsonError("fake grading model had no remaining answer")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _response_from_raw(raw: str, expected_indexes: tuple[int, ...], extra_turn_index: int | None) -> GraderModelResponse:
    """Parse a scripted answer, optionally adding a missing turn.

    Args:
        raw: Scripted model JSON.
        expected_indexes: Turns that were requested.
        extra_turn_index: Optional turn index that does not exist.

    Returns:
        A model response.

    Raises:
        GraderInvalidJsonError: The scripted JSON cannot be parsed.
    """

    from northcrest_sales.receptionist.after_call.model_json import parse_grader_model_json

    response = parse_grader_model_json(raw, expected_indexes)
    if extra_turn_index is None:
        return response
    extra = _grade(extra_turn_index, TurnVerdict.CORRECT_TOOL, "", "Invented turn.", False, "", "")
    return GraderModelResponse(turn_grades=response.turn_grades + (extra,), raw_text=raw)


def _rule_based_response(request: GraderModelRequest, extra_turn_index: int | None) -> GraderModelResponse:
    """Grade redacted transcript data with deterministic rules.

    Args:
        request: The grading request.
        extra_turn_index: Optional turn index that does not exist.

    Returns:
        Grades for every requested turn.
    """

    payload = json.loads(request.transcript_json)
    grades: list[ModelTurnGrade] = []
    for row in payload.get("turns") or []:
        turn = _turn_from_payload(row)
        earlier = tuple(_turn_from_payload(row) for row in payload.get("earlier_turns") or [])
        finding = deterministic_finding_for_turn(
            turn,
            company_id=request.company_id,
            booking_enabled=bool(payload.get("booking_enabled")),
            earlier_turns=earlier,
            earlier_turns_missing=bool(payload.get("earlier_turns_missing")),
            later_turns=tuple(_turn_from_payload(item) for item in payload.get("later_turns") or []),
            context=_context_from_payload(request.company_id, payload),
            call_hung_up=str(payload.get("final_outcome") or "") == "hung_up",
        )
        if finding is not None:
            called = turn.called_tool.name if turn.called_tool is not None else ""
            grades.append(
                _grade(
                    finding.turn_index,
                    finding.verdict,
                    finding.expected_tool,
                    finding.reason,
                    finding.verdict is TurnVerdict.MISSED_TOOL,
                    finding.expected_tool,
                    called,
                )
            )
            continue
        grades.append(_judge_open_turn(turn))
    if extra_turn_index is not None:
        grades.append(_grade(extra_turn_index, TurnVerdict.CORRECT_TOOL, "", "Invented turn.", False, "", ""))
    raw = json.dumps(
        {
            "turn_grades": [
                {
                    "turn_index": grade.turn_index,
                    "verdict": grade.verdict.value,
                    "expected_tool": grade.expected_tool,
                    "reason": grade.reason,
                    "tool_needed": grade.tool_needed,
                    "required_tool": grade.required_tool,
                    "called_tool": grade.called_tool,
                    "caller_needs_person": grade.caller_needs_person,
                    "person_reason": grade.person_reason,
                    "reply_promised_person": grade.reply_promised_person,
                    "reply_promised_lookup": grade.reply_promised_lookup,
                    "caller_wants_callback": grade.caller_wants_callback,
                    "reply_asked_for_callback_number": grade.reply_asked_for_callback_number,
                    "reply_read_back_details": grade.reply_read_back_details,
                }
                for grade in grades
            ]
        }
    )
    return GraderModelResponse(turn_grades=tuple(grades), raw_text=raw)


def _context_from_payload(company_id: str, payload: dict) -> GradeCallContext:
    """Build grading context from the redacted request payload.

    Args:
        company_id: Trusted company id from the request.
        payload: The transcript JSON sent to the model.

    Returns:
        Context with any company facts that were supplied.
    """

    facts = payload.get("company_facts") if isinstance(payload.get("company_facts"), dict) else {}
    zips = facts.get("service_zips") or ()
    if not isinstance(zips, (list, tuple)):
        zips = ()
    return GradeCallContext(
        company_id=company_id,
        hours=str(facts.get("hours") or "").strip(),
        visit_fee=str(facts.get("visit_fee") or "").strip(),
        service_zips=tuple(str(item).strip() for item in zips if str(item).strip()),
    )


def _judge_open_turn(turn: CallTurnRecord) -> ModelTurnGrade:
    """Judge a turn that code did not already decide.

    Args:
        turn: One redacted turn rebuilt from the request.

    Returns:
        A model-style grade.
    """

    expected = expected_tool_from_state(turn)
    called = turn.called_tool.name if turn.called_tool is not None else ""
    if expected and not called:
        return _grade(turn.turn_index, TurnVerdict.MISSED_TOOL, expected, f"{expected} was needed and was not called.", True, expected, "")
    if expected and called and called != expected:
        return _grade(
            turn.turn_index,
            TurnVerdict.WRONG_TOOL,
            expected,
            f"{called} was called, but {expected} was needed.",
            True,
            expected,
            called,
        )
    if not called:
        return _grade(turn.turn_index, TurnVerdict.CORRECT_TOOL, "", "No tool was needed, and none was called.", False, "", "")
    return _grade(turn.turn_index, TurnVerdict.CORRECT_TOOL, called, "The called tool matches this turn.", True, called, called)


def _grade(
    turn_index: int,
    verdict: TurnVerdict,
    expected_tool: str,
    reason: str,
    tool_needed: bool,
    required_tool: str,
    called_tool: str,
) -> ModelTurnGrade:
    """Build one structured fake model grade.

    Args:
        turn_index: The turn being graded.
        verdict: The verdict.
        expected_tool: The expected tool name.
        reason: A short reason.
        tool_needed: Whether a tool had to be called.
        required_tool: The required tool name, or empty.
        called_tool: The tool that was called, or empty.

    Returns:
        A structured model turn grade.
    """

    return ModelTurnGrade(turn_index, verdict, expected_tool, reason, tool_needed, required_tool, called_tool)


def _turn_from_payload(row: object) -> CallTurnRecord:
    """Rebuild a turn from the redacted request payload.

    Args:
        row: One turn object from transcript JSON.

    Returns:
        A turn record the fact checker can read.
    """

    from northcrest_sales.receptionist.after_call.types import CalledTool, NamedText, ToolResultFacts

    data = row if isinstance(row, dict) else {}
    called_raw = data.get("called_tool")
    called = None
    if isinstance(called_raw, dict) and called_raw.get("name"):
        arguments = called_raw.get("arguments") if isinstance(called_raw.get("arguments"), dict) else {}
        called = CalledTool(
            name=str(called_raw.get("name")),
            arguments=tuple(NamedText(str(key), str(arguments[key])) for key in arguments),
        )
    result_raw = data.get("tool_result")
    result = None
    if isinstance(result_raw, dict):
        result = ToolResultFacts(
            ok=bool(result_raw.get("ok", True)),
            status=str(result_raw.get("status") or ""),
            confirmed=result_raw.get("confirmed") is True,
            booked=result_raw.get("booked") is True,
            price="",
            arrival="",
            in_area=None,
            summary=str(result_raw.get("summary") or ""),
        )
    allowed = data.get("allowed_tools") if isinstance(data.get("allowed_tools"), list) else []
    return CallTurnRecord(
        turn_index=int(data.get("turn_index") or 0),
        caller_text=str(data.get("caller_text") or ""),
        state=CallState(str(data.get("state") or "UNDERSTAND")),
        allowed_tools=tuple(str(name) for name in allowed),
        called_tool=called,
        tool_result=result,
        reply_text=str(data.get("reply_text") or ""),
        caller_confirmed=bool(data.get("caller_confirmed")),
    )
