"""Grade receptionist tool choices after a call ends. This never runs on a live call."""

from __future__ import annotations

from northcrest_sales.receptionist.after_call.consistency import model_verdict_contradicts_itself, review_grade_for_contradiction
from northcrest_sales.receptionist.after_call.errors import (
    GraderInvalidJsonError,
    GraderMissingApiKeyError,
    GraderRateLimitError,
    GraderTimeoutError,
)
from northcrest_sales.receptionist.after_call.facts import (
    deterministic_finding_for_turn,
    earlier_turns_for,
    transfer_or_message_is_required,
    turn_asked_for_missing_detail,
    turn_is_missing_earlier_context,
)
from northcrest_sales.receptionist.after_call.meaning import CallerMeaningPort
from northcrest_sales.receptionist.after_call.messages import chunked_message, injection_message, message_for
from northcrest_sales.receptionist.after_call.model_json import model_graded_a_missing_turn
from northcrest_sales.receptionist.after_call.port import AfterCallGraderModelPort
from northcrest_sales.receptionist.after_call.prompt import (
    build_grader_model_request,
    caller_words_look_like_instructions,
    split_turns_into_bounded_chunks,
    transcript_needs_chunks,
)
from northcrest_sales.receptionist.after_call.types import (
    DEFAULT_CHUNK_LIMITS,
    AfterCallGradeResult,
    CallTurnRecord,
    DeterministicTurnFinding,
    FinishedCallRecord,
    GradeCallContext,
    GradeChunkLimits,
    GradeOutcomeCode,
    GraderModelRequest,
    GraderModelResponse,
    GradeScore,
    ModelTurnGrade,
    TurnGrade,
    TurnVerdict,
)
from northcrest_sales.receptionist.tools import ALL_TOOLS

_PROBLEM_VERDICTS = frozenset(
    {
        TurnVerdict.WRONG_TOOL,
        TurnVerdict.MISSED_TOOL,
        TurnVerdict.UNNEEDED_TOOL,
        TurnVerdict.WRONG_ARGUMENTS,
        TurnVerdict.UNSUPPORTED_CLAIM,
        TurnVerdict.UNSURE,
        TurnVerdict.NEEDS_HUMAN_REVIEW,
    }
)


def grade_receptionist_tool_choices_after_call(
    call_record: FinishedCallRecord,
    context: GradeCallContext,
    model: AfterCallGraderModelPort,
    *,
    chunk_limits: GradeChunkLimits | None = None,
    meaning: CallerMeaningPort | None = None,
) -> AfterCallGradeResult:
    """Grade how the receptionist chose tools after the call has ended.

    Args:
        call_record: The finished call, with per-turn tools and replies.
        context: Trusted caller context. The company id comes from here only.
        model: The grading model port. Fakes are used when no key is present.
        chunk_limits: Optional bounds for a long transcript.
        meaning: Optional caller-meaning detector. Later person-label or
            embedding detectors can plug in here. The default uses code rules only.

    Returns:
        Per-turn verdicts, a score, a stable outcome code, and a plain-language message.
        A failed grade is never marked as a pass.
    """

    company_id = str(context.company_id or "").strip()
    if not company_id:
        return _failed(GradeOutcomeCode.MISSING_COMPANY_ID, company_id="", call_id=call_record.call_id)
    early = _early_exit(call_record, company_id)
    if early is not None:
        return early
    limits = chunk_limits or DEFAULT_CHUNK_LIMITS
    try:
        model_grades = _grade_all_chunks(call_record, company_id, model, limits)
    except GraderTimeoutError:
        return _failed(GradeOutcomeCode.MODEL_TIMEOUT, company_id, call_record.call_id)
    except GraderRateLimitError:
        return _failed(GradeOutcomeCode.RATE_LIMIT, company_id, call_record.call_id)
    except GraderMissingApiKeyError:
        return _failed(GradeOutcomeCode.MISSING_API_KEY, company_id, call_record.call_id)
    except GraderInvalidJsonError:
        return _failed(GradeOutcomeCode.INVALID_MODEL_JSON, company_id, call_record.call_id)
    known = tuple(turn.turn_index for turn in call_record.turns)
    if model_graded_a_missing_turn(GraderModelResponse(model_grades, ""), known):
        return _failed(GradeOutcomeCode.MODEL_GRADED_MISSING_TURN, company_id, call_record.call_id)
    turn_grades = _overlay_code_facts(call_record, company_id, model_grades, meaning)
    return _finished_result(call_record, company_id, turn_grades, limits)


def _early_exit(call_record: FinishedCallRecord, company_id: str) -> AfterCallGradeResult | None:
    """Handle empty calls and hang-ups before any model request.

    Args:
        call_record: The finished call.
        company_id: Trusted company id.

    Returns:
        A result when there is nothing to grade, otherwise none.
    """

    if call_record.hung_up_before_speaking:
        return _failed(GradeOutcomeCode.HUNG_UP_BEFORE_SPEAKING, company_id, call_record.call_id)
    if not call_record.turns:
        return _failed(GradeOutcomeCode.EMPTY_TRANSCRIPT, company_id, call_record.call_id)
    if _turns_are_malformed(call_record.turns):
        return _failed(GradeOutcomeCode.MISSING_OR_MALFORMED_TURN, company_id, call_record.call_id)
    return None


def _turns_are_malformed(turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when turn indexes are missing, repeated, or out of order.

    Args:
        turns: Parsed turns.

    Returns:
        True when the turn list cannot be graded safely.
    """

    indexes = [turn.turn_index for turn in turns]
    if any(index < 0 for index in indexes):
        return True
    return len(indexes) != len(set(indexes))


def _grade_all_chunks(
    call_record: FinishedCallRecord,
    company_id: str,
    model: AfterCallGraderModelPort,
    limits: GradeChunkLimits,
) -> tuple[ModelTurnGrade, ...]:
    """Grade every chunk and keep every turn.

    Args:
        call_record: The finished call.
        company_id: Trusted company id.
        model: The grading model port.
        limits: Chunk size bounds.

    Returns:
        Model grades for every turn.

    Raises:
        GraderTimeoutError: A chunk timed out.
        GraderRateLimitError: A chunk hit a rate limit.
        GraderInvalidJsonError: A chunk stayed incomplete after one retry.
        GraderMissingApiKeyError: A live model had no key.
    """

    chunks = split_turns_into_bounded_chunks(call_record.turns, limits.max_turns, limits.max_characters)
    grades: list[ModelTurnGrade] = []
    for chunk in chunks:
        request = build_grader_model_request(call_record, chunk, company_id)
        response = _grade_chunk_with_one_retry(model, request)
        grades.extend(response.turn_grades)
    return tuple(grades)


def _grade_chunk_with_one_retry(model: AfterCallGraderModelPort, request: GraderModelRequest) -> GraderModelResponse:
    """Call the model, and retry once when the JSON is incomplete.

    Args:
        model: The grading model port.
        request: One chunk request.

    Returns:
        A complete model response for this chunk.

    Raises:
        GraderInvalidJsonError: Both attempts returned incomplete JSON.
        GraderTimeoutError: The model timed out.
        GraderRateLimitError: The model hit a rate limit.
        GraderMissingApiKeyError: A live model had no key.
    """

    try:
        return _require_complete_chunk(model.grade_receptionist_turns(request), request.turn_indexes)
    except GraderInvalidJsonError:
        return _require_complete_chunk(model.grade_receptionist_turns(request), request.turn_indexes)


def _require_complete_chunk(response: GraderModelResponse, expected_indexes: tuple[int, ...]) -> GraderModelResponse:
    """Reject a chunk answer that skipped a requested turn.

    Args:
        response: The model response.
        expected_indexes: Turns that were sent.

    Returns:
        The same response when every requested turn is present.

    Raises:
        GraderInvalidJsonError: A requested turn is missing.
    """

    found = {grade.turn_index for grade in response.turn_grades}
    if any(index not in found for index in expected_indexes):
        raise GraderInvalidJsonError("model JSON is missing a requested turn")
    return response


def _overlay_code_facts(
    call_record: FinishedCallRecord,
    company_id: str,
    model_grades: tuple[ModelTurnGrade, ...],
    meaning: CallerMeaningPort | None,
) -> tuple[TurnGrade, ...]:
    """Let deterministic facts override the model on the same turn.

    Args:
        call_record: The finished call.
        company_id: Trusted company id.
        model_grades: Grades returned by the model.
        meaning: Optional caller-meaning detector.

    Returns:
        One final grade per turn, in call order.
    """

    by_index = {grade.turn_index: grade for grade in model_grades}
    final: list[TurnGrade] = []
    for turn in call_record.turns:
        finding = deterministic_finding_for_turn(
            turn,
            company_id=company_id,
            booking_enabled=call_record.booking_enabled,
            earlier_turns=earlier_turns_for(call_record, turn),
            earlier_turns_missing=turn_is_missing_earlier_context(call_record, turn),
            meaning=meaning,
        )
        if finding is not None:
            final.append(_from_finding(finding))
            continue
        model_grade = by_index.get(turn.turn_index)
        if model_grade is None:
            final.append(TurnGrade(turn.turn_index, TurnVerdict.NEEDS_HUMAN_REVIEW, "", "The model did not grade this turn."))
            continue
        if model_verdict_contradicts_itself(model_grade, turn):
            reviewed = review_grade_for_contradiction(model_grade)
            final.append(TurnGrade(reviewed.turn_index, reviewed.verdict, reviewed.expected_tool, reviewed.reason))
            continue
        if model_grade.verdict in {TurnVerdict.UNSURE, TurnVerdict.NEEDS_HUMAN_REVIEW}:
            final.append(
                TurnGrade(
                    model_grade.turn_index,
                    TurnVerdict.NEEDS_HUMAN_REVIEW,
                    model_grade.expected_tool,
                    "The grading model was unsure, so this turn needs human review.",
                )
            )
            continue
        if turn.called_tool is None and model_grade.verdict in {TurnVerdict.UNNEEDED_TOOL, TurnVerdict.WRONG_ARGUMENTS}:
            final.append(
                TurnGrade(
                    turn.turn_index,
                    TurnVerdict.NEEDS_HUMAN_REVIEW,
                    "",
                    "No tool was called, so unneeded_tool and wrong_arguments do not apply. This turn needs human review.",
                )
            )
            continue
        if _false_missed_detail(turn, call_record, meaning, model_grade):
            final.append(
                TurnGrade(
                    turn.turn_index,
                    TurnVerdict.CORRECT_TOOL,
                    "",
                    "No tool was needed. The reply asked for a missing detail.",
                )
            )
            continue
        final.append(TurnGrade(model_grade.turn_index, model_grade.verdict, model_grade.expected_tool, model_grade.reason))
    return tuple(final)


def _false_missed_detail(
    turn: CallTurnRecord,
    call_record: FinishedCallRecord,
    meaning: CallerMeaningPort | None,
    model_grade: ModelTurnGrade,
) -> bool:
    """Return True when a missed-tool grade only reflects a request for a detail.

    Args:
        turn: The turn being graded.
        call_record: The finished call.
        meaning: Optional caller-meaning detector.
        model_grade: The model grade for this turn.

    Returns:
        True when asking for a detail should stay correct.
    """

    if model_grade.verdict is not TurnVerdict.MISSED_TOOL:
        return False
    if model_grade.required_tool in {"transfer_to_human", "take_message"} or model_grade.expected_tool in {
        "transfer_to_human",
        "take_message",
    }:
        return False
    if not turn_asked_for_missing_detail(turn):
        return False
    earlier = earlier_turns_for(call_record, turn)
    return not transfer_or_message_is_required(turn, earlier, meaning)


def _from_finding(finding: DeterministicTurnFinding) -> TurnGrade:
    """Convert a code finding into a turn grade.

    Args:
        finding: The deterministic finding.

    Returns:
        The matching turn grade.
    """

    return TurnGrade(finding.turn_index, finding.verdict, finding.expected_tool, finding.reason)


def _finished_result(
    call_record: FinishedCallRecord,
    company_id: str,
    turn_grades: tuple[TurnGrade, ...],
    limits: GradeChunkLimits,
) -> AfterCallGradeResult:
    """Build the successful grading result and choose the path message.

    Args:
        call_record: The finished call.
        company_id: Trusted company id.
        turn_grades: Final per-turn grades.
        limits: Chunk size bounds.

    Returns:
        A graded result. passed is True only when every turn is correct.
    """

    score = _score(turn_grades)
    problems = any(grade.verdict in _PROBLEM_VERDICTS for grade in turn_grades)
    unknown = _has_unknown_tool(call_record)
    review = any(grade.verdict is TurnVerdict.NEEDS_HUMAN_REVIEW for grade in turn_grades)
    chunked = transcript_needs_chunks(call_record.turns, limits.max_turns, limits.max_characters)
    injection = caller_words_look_like_instructions(call_record)
    outcome, message = _success_outcome(call_record, turn_grades, problems, unknown, review, chunked, injection)
    passed = (
        (not problems)
        and (not unknown)
        and (not review)
        and outcome
        in {
            GradeOutcomeCode.GRADED_NO_PROBLEMS,
            GradeOutcomeCode.NO_TOOL_NEEDED,
            GradeOutcomeCode.TRANSCRIPT_GRADED_IN_CHUNKS,
            GradeOutcomeCode.PROMPT_INJECTION_TREATED_AS_DATA,
        }
    )
    return AfterCallGradeResult(
        outcome_code=outcome,
        message=message,
        company_id=company_id,
        call_id=call_record.call_id,
        turn_grades=turn_grades,
        score=score,
        graded=True,
        passed=passed,
        graded_in_chunks=chunked,
        treated_caller_words_as_data=injection,
    )


def _success_outcome(
    call_record: FinishedCallRecord,
    turn_grades: tuple[TurnGrade, ...],
    problems: bool,
    unknown: bool,
    review: bool,
    chunked: bool,
    injection: bool,
) -> tuple[GradeOutcomeCode, str]:
    """Choose the outcome code and message for a completed grade.

    Args:
        call_record: The finished call.
        turn_grades: Final per-turn grades.
        problems: True when any turn was not correct.
        unknown: True when a called tool name is unknown.
        review: True when any turn needs human review.
        chunked: True when the transcript was graded in parts.
        injection: True when caller words looked like instructions.

    Returns:
        The outcome code and the plain-language message.
    """

    if unknown:
        return GradeOutcomeCode.UNKNOWN_TOOL_NAME, message_for(GradeOutcomeCode.UNKNOWN_TOOL_NAME)
    if review and call_record.earlier_turns_missing:
        return GradeOutcomeCode.MISSING_EARLIER_TURNS, _review_message(GradeOutcomeCode.MISSING_EARLIER_TURNS, chunked)
    if review:
        return GradeOutcomeCode.NEEDS_HUMAN_REVIEW, _review_message(GradeOutcomeCode.NEEDS_HUMAN_REVIEW, chunked)
    if chunked:
        return GradeOutcomeCode.TRANSCRIPT_GRADED_IN_CHUNKS, chunked_message(with_problems=problems)
    if injection:
        return GradeOutcomeCode.PROMPT_INJECTION_TREATED_AS_DATA, injection_message(with_problems=problems)
    if _no_tool_needed(call_record, turn_grades):
        return GradeOutcomeCode.NO_TOOL_NEEDED, message_for(GradeOutcomeCode.NO_TOOL_NEEDED)
    if problems:
        return GradeOutcomeCode.GRADED_WITH_PROBLEMS, message_for(GradeOutcomeCode.GRADED_WITH_PROBLEMS)
    return GradeOutcomeCode.GRADED_NO_PROBLEMS, message_for(GradeOutcomeCode.GRADED_NO_PROBLEMS)


def _review_message(outcome_code: GradeOutcomeCode, chunked: bool) -> str:
    """Build a review message, and say when the transcript was graded in parts.

    Args:
        outcome_code: The review outcome.
        chunked: True when the transcript was graded in parts.

    Returns:
        The plain-language message.
    """

    message = message_for(outcome_code)
    if not chunked:
        return message
    return f"{message_for(GradeOutcomeCode.TRANSCRIPT_GRADED_IN_CHUNKS)} {message}"


def _no_tool_needed(call_record: FinishedCallRecord, turn_grades: tuple[TurnGrade, ...]) -> bool:
    """Return True when no turn called a tool and every verdict is correct.

    Args:
        call_record: The finished call.
        turn_grades: Final per-turn grades.

    Returns:
        True for the no-tool-needed path.
    """

    if any(turn.called_tool is not None for turn in call_record.turns):
        return False
    return all(grade.verdict is TurnVerdict.CORRECT_TOOL for grade in turn_grades)


def _has_unknown_tool(call_record: FinishedCallRecord) -> bool:
    """Return True when any called tool is outside the receptionist contract.

    Args:
        call_record: The finished call.

    Returns:
        True when an unknown tool name was recorded.
    """

    for turn in call_record.turns:
        if turn.called_tool is not None and turn.called_tool.name not in ALL_TOOLS:
            return True
    return False


def _score(turn_grades: tuple[TurnGrade, ...]) -> GradeScore:
    """Count verdicts and compute the share of correct turns.

    Args:
        turn_grades: Final per-turn grades.

    Returns:
        The overall score and raw counts.
    """

    counts = {verdict: 0 for verdict in TurnVerdict}
    for grade in turn_grades:
        counts[grade.verdict] += 1
    total = len(turn_grades)
    overall = (counts[TurnVerdict.CORRECT_TOOL] / total) if total else 0.0
    return GradeScore(
        overall=overall,
        turns_graded=total,
        correct_tool=counts[TurnVerdict.CORRECT_TOOL],
        wrong_tool=counts[TurnVerdict.WRONG_TOOL],
        missed_tool=counts[TurnVerdict.MISSED_TOOL],
        unneeded_tool=counts[TurnVerdict.UNNEEDED_TOOL],
        wrong_arguments=counts[TurnVerdict.WRONG_ARGUMENTS],
        unsupported_claim=counts[TurnVerdict.UNSUPPORTED_CLAIM],
        unsure=counts[TurnVerdict.UNSURE],
        needs_human_review=counts[TurnVerdict.NEEDS_HUMAN_REVIEW],
    )


def _failed(outcome_code: GradeOutcomeCode, company_id: str, call_id: str) -> AfterCallGradeResult:
    """Build a failed grade. passed is always False.

    Args:
        outcome_code: Why grading did not produce a pass.
        company_id: Trusted company id, or empty.
        call_id: The call id from the record.

    Returns:
        A result with no score and passed set to False.
    """

    return AfterCallGradeResult(
        outcome_code=outcome_code,
        message=message_for(outcome_code),
        company_id=company_id,
        call_id=call_id,
        turn_grades=(),
        score=None,
        graded=False,
        passed=False,
        graded_in_chunks=False,
        treated_caller_words_as_data=False,
    )
