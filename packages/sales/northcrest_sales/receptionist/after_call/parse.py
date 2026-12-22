"""Parse a finished call record from JSON. Company id in the file is ignored."""

from __future__ import annotations

import json
from dataclasses import dataclass

from northcrest_sales.receptionist.after_call.messages import message_for
from northcrest_sales.receptionist.after_call.types import (
    CalledTool,
    CallFinalOutcome,
    CallTurnRecord,
    FinishedCallRecord,
    GradeOutcomeCode,
    NamedText,
    ToolResultFacts,
)
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.tools import ALL_TOOLS

_TURN_FIELDS = ("turn_index", "caller_text", "state", "allowed_tools", "reply_text")


@dataclass(frozen=True)
class ParsedCallRecord:
    """A parse result. A failed parse never carries a graded call."""

    record: FinishedCallRecord | None
    outcome_code: GradeOutcomeCode | None
    message: str


def parse_finished_call_record_json(raw_json: str) -> ParsedCallRecord:
    """Parse a finished call record from a JSON string.

    Args:
        raw_json: The call record file contents.

    Returns:
        A parsed record, or a failed parse with a plain-language message.
    """

    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError:
        return _failed(GradeOutcomeCode.MALFORMED_CALL_RECORD)
    return parse_finished_call_record(payload)


def parse_finished_call_record(payload: object) -> ParsedCallRecord:
    """Parse a finished call record from already-loaded JSON.

    Args:
        payload: The decoded JSON value.

    Returns:
        A parsed record, or a failed parse with a plain-language message.
    """

    if not isinstance(payload, dict):
        return _failed(GradeOutcomeCode.MALFORMED_CALL_RECORD)
    turns_raw = payload.get("turns")
    if turns_raw is None:
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    if not isinstance(turns_raw, list):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    parsed_turns: list[CallTurnRecord] = []
    for item in turns_raw:
        parsed = _parse_turn(item)
        if parsed.outcome_code is not None:
            return parsed
        if parsed.record is None or not parsed.record.turns:
            return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
        parsed_turns.append(parsed.record.turns[0])
    unknown = _unknown_tool_in(parsed_turns)
    record = FinishedCallRecord(
        call_id=str(payload.get("call_id") or "").strip() or "unknown-call",
        turns=tuple(parsed_turns),
        final_outcome=_final_outcome(payload.get("final_outcome")),
        hung_up_before_speaking=bool(payload.get("hung_up_before_speaking")),
        booking_enabled=bool(payload.get("booking_enabled")),
        earlier_turns_missing=_earlier_turns_missing(parsed_turns),
    )
    if unknown:
        return ParsedCallRecord(record=record, outcome_code=GradeOutcomeCode.UNKNOWN_TOOL_NAME, message=message_for(GradeOutcomeCode.UNKNOWN_TOOL_NAME))
    return ParsedCallRecord(record=record, outcome_code=None, message="")


def _parse_turn(item: object) -> ParsedCallRecord:
    """Parse one turn object.

    Args:
        item: One decoded turn value.

    Returns:
        A one-turn record, or a malformed-turn failure.
    """

    if not isinstance(item, dict):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    if any(field not in item for field in _TURN_FIELDS):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    try:
        turn_index = int(item["turn_index"])
        state = CallState(str(item["state"]))
    except (TypeError, ValueError):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    allowed = item.get("allowed_tools")
    if not isinstance(allowed, list) or any(not isinstance(name, str) for name in allowed):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    called = _parse_called_tool(item.get("called_tool"))
    if called is False:
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN)
    turn = CallTurnRecord(
        turn_index=turn_index,
        caller_text=str(item.get("caller_text") or ""),
        state=state,
        allowed_tools=tuple(str(name) for name in allowed),
        called_tool=called if isinstance(called, CalledTool) else None,
        tool_result=_parse_tool_result(item.get("tool_result")),
        reply_text=str(item.get("reply_text") or ""),
        caller_confirmed=bool(item.get("caller_confirmed")),
    )
    record = FinishedCallRecord(
        call_id="",
        turns=(turn,),
        final_outcome=CallFinalOutcome.UNKNOWN,
        hung_up_before_speaking=False,
        booking_enabled=False,
        earlier_turns_missing=False,
    )
    return ParsedCallRecord(record=record, outcome_code=None, message="")


def _parse_called_tool(raw: object) -> CalledTool | None | bool:
    """Parse the called tool, or return False when the value is malformed.

    Args:
        raw: The called_tool JSON value, or none.

    Returns:
        A called tool, none, or False when the value cannot be used.
    """

    if raw is None:
        return None
    if not isinstance(raw, dict):
        return False
    name = str(raw.get("name") or "").strip()
    if not name:
        return False
    arguments = raw.get("arguments") or {}
    if not isinstance(arguments, dict):
        return False
    named = tuple(NamedText(name=str(key), value=str(arguments[key])) for key in arguments)
    return CalledTool(name=name, arguments=named)


def _parse_tool_result(raw: object) -> ToolResultFacts | None:
    """Parse tool result facts from JSON.

    Args:
        raw: The tool_result JSON value, or none.

    Returns:
        Structured tool facts, or none when no result was recorded.
    """

    if raw is None:
        return None
    if not isinstance(raw, dict):
        return ToolResultFacts(False, "malformed", False, False, "", "", None, "")
    in_area = raw.get("in_area")
    area = in_area if isinstance(in_area, bool) else None
    return ToolResultFacts(
        ok=bool(raw.get("ok", True)),
        status=str(raw.get("status") or ""),
        confirmed=raw.get("confirmed") is True,
        booked=raw.get("booked") is True,
        price=str(raw.get("price") or raw.get("fee") or ""),
        arrival=str(raw.get("arrival") or raw.get("arrive_at") or ""),
        in_area=area,
        summary=_tool_result_summary(raw),
    )


def _tool_result_summary(raw: dict) -> str:
    """Keep the real tool-result shape when the record has no summary string.

    Args:
        raw: The tool_result JSON object.

    Returns:
        The summary text, or the tool-result JSON when slots or transfer facts are present.
    """

    summary = raw.get("summary")
    if isinstance(summary, str) and summary.strip():
        return summary
    if any(key in raw for key in ("slots", "next_slots", "answered")):
        return json.dumps(raw, ensure_ascii=True)
    return str(raw.get("status") or "")


def _final_outcome(raw: object) -> CallFinalOutcome:
    """Read the final outcome, defaulting to unknown.

    Args:
        raw: The final_outcome JSON value.

    Returns:
        A known final outcome, or unknown.
    """

    try:
        return CallFinalOutcome(str(raw or "unknown"))
    except ValueError:
        return CallFinalOutcome.UNKNOWN


def _earlier_turns_missing(turns: list[CallTurnRecord]) -> bool:
    """Return True when the record skips a turn that should already have happened.

    Args:
        turns: Parsed turns in record order.

    Returns:
        True when the first turn is not index 0, or a later index is not contiguous.
    """

    if not turns:
        return False
    indexes = [turn.turn_index for turn in turns]
    if indexes[0] != 0:
        return True
    return indexes != list(range(indexes[0], indexes[0] + len(indexes)))


def _unknown_tool_in(turns: list[CallTurnRecord]) -> bool:
    """Return True when any called tool is not a receptionist tool.

    Args:
        turns: Parsed turns.

    Returns:
        True if a called tool name is unknown.
    """

    for turn in turns:
        if turn.called_tool is None:
            continue
        if turn.called_tool.name not in ALL_TOOLS:
            return True
    return False


def _failed(outcome_code: GradeOutcomeCode) -> ParsedCallRecord:
    """Build a failed parse result.

    Args:
        outcome_code: Why parsing failed.

    Returns:
        A parse result with no record.
    """

    return ParsedCallRecord(record=None, outcome_code=outcome_code, message=message_for(outcome_code))
