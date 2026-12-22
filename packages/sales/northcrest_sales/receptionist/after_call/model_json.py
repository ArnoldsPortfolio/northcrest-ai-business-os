"""Parse grading-model JSON into typed turn grades."""

from __future__ import annotations

import json

from northcrest_sales.receptionist.after_call.errors import GraderInvalidJsonError
from northcrest_sales.receptionist.after_call.types import GraderModelResponse, ModelTurnGrade, QuotedCallerFact, TurnVerdict

_REQUIRED = (
    "turn_index",
    "verdict",
    "expected_tool",
    "reason",
    "tool_needed",
    "required_tool",
    "called_tool",
)


def parse_grader_model_json(raw_text: str, expected_indexes: tuple[int, ...]) -> GraderModelResponse:
    """Parse one model answer and require a grade for every requested turn.

    Args:
        raw_text: The model output.
        expected_indexes: Turn indexes that were sent in this request.

    Returns:
        Typed grades for those turns.

    Raises:
        GraderInvalidJsonError: The answer is missing, incomplete, or not JSON.
    """

    payload = _load_object(raw_text)
    rows = payload.get("turn_grades")
    if not isinstance(rows, list) or not rows:
        raise GraderInvalidJsonError("model JSON is missing turn_grades")
    grades = tuple(_parse_row(row) for row in rows)
    found = tuple(grade.turn_index for grade in grades)
    if any(index not in expected_indexes for index in found):
        return GraderModelResponse(turn_grades=grades, raw_text=raw_text)
    missing = [index for index in expected_indexes if index not in found]
    if missing:
        raise GraderInvalidJsonError("model JSON is missing a requested turn")
    return GraderModelResponse(turn_grades=grades, raw_text=raw_text)


def model_graded_a_missing_turn(response: GraderModelResponse, known_indexes: tuple[int, ...]) -> bool:
    """Return True when the model graded a turn that was not in the call.

    Args:
        response: Parsed model grades.
        known_indexes: Every turn index in the finished call.

    Returns:
        True when any graded index is unknown.
    """

    return any(grade.turn_index not in known_indexes for grade in response.turn_grades)


def _load_object(raw_text: str) -> dict[str, object]:
    """Load a JSON object from model text.

    Args:
        raw_text: The model output.

    Returns:
        The decoded object.

    Raises:
        GraderInvalidJsonError: The text is not a JSON object.
    """

    text = str(raw_text or "").strip()
    if not text:
        raise GraderInvalidJsonError("model JSON is empty")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GraderInvalidJsonError("model JSON is invalid") from exc
    if not isinstance(payload, dict):
        raise GraderInvalidJsonError("model JSON is not an object")
    return payload


def _parse_row(row: object) -> ModelTurnGrade:
    """Parse one model turn grade.

    Args:
        row: One item from turn_grades.

    Returns:
        A typed model turn grade.

    Raises:
        GraderInvalidJsonError: A required field is missing or the verdict is unknown.
    """

    if not isinstance(row, dict):
        raise GraderInvalidJsonError("a turn grade is not an object")
    if any(field not in row for field in _REQUIRED):
        raise GraderInvalidJsonError("a turn grade is incomplete")
    try:
        verdict = TurnVerdict(str(row["verdict"]))
        turn_index = int(row["turn_index"])
    except (TypeError, ValueError) as exc:
        raise GraderInvalidJsonError("a turn grade has an unknown verdict") from exc
    reason = str(row.get("reason") or "").strip()
    if not reason:
        raise GraderInvalidJsonError("a turn grade is missing a reason")
    if not isinstance(row.get("tool_needed"), bool):
        raise GraderInvalidJsonError("a turn grade is missing tool_needed")
    for field in (
        "caller_needs_person",
        "reply_promised_person",
        "reply_promised_lookup",
        "caller_wants_callback",
        "reply_asked_for_callback_number",
        "reply_read_back_details",
    ):
        if field in row and not isinstance(row.get(field), bool):
            raise GraderInvalidJsonError(f"a turn grade has a non-boolean {field}")
    return ModelTurnGrade(
        turn_index=turn_index,
        verdict=verdict,
        expected_tool=str(row.get("expected_tool") or ""),
        reason=reason,
        tool_needed=bool(row.get("tool_needed")),
        required_tool=str(row.get("required_tool") or ""),
        called_tool=str(row.get("called_tool") or ""),
        caller_needs_person=bool(row.get("caller_needs_person")),
        person_reason=str(row.get("person_reason") or ""),
        reply_promised_person=bool(row.get("reply_promised_person")),
        reply_promised_lookup=bool(row.get("reply_promised_lookup")),
        caller_wants_callback=bool(row.get("caller_wants_callback")),
        reply_asked_for_callback_number=bool(row.get("reply_asked_for_callback_number")),
        reply_read_back_details=bool(row.get("reply_read_back_details")),
        latest_caller_name=_parse_quoted_fact(row.get("latest_caller_name")),
        latest_caller_address=_parse_quoted_fact(row.get("latest_caller_address")),
        latest_caller_phone=_parse_quoted_fact(row.get("latest_caller_phone")),
        latest_chosen_slot=_parse_quoted_fact(row.get("latest_chosen_slot")),
        person_request_quote=_optional_text(row.get("person_request_quote")),
    )


def _parse_quoted_fact(raw: object) -> QuotedCallerFact | None:
    """Parse one quoted caller fact. Null means the caller did not state it.

    Args:
        raw: The model field, or none.

    Returns:
        A quoted fact, or none when the field is missing or null.
    """

    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise GraderInvalidJsonError("a quoted caller fact is not an object")
    value = raw.get("value")
    quote = raw.get("quote")
    turn_index = raw.get("turn_index")
    if value is None or quote is None or turn_index is None:
        return QuotedCallerFact(None, None, None)
    try:
        index = int(turn_index)
    except (TypeError, ValueError) as exc:
        raise GraderInvalidJsonError("a quoted caller fact has a bad turn number") from exc
    return QuotedCallerFact(str(value), index, str(quote))


def _optional_text(raw: object) -> str | None:
    """Return stripped text, or none.

    Args:
        raw: A model field.

    Returns:
        The text, or none when it was not supplied.
    """

    if raw is None:
        return None
    text = str(raw).strip()
    return text or None
