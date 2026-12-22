"""Plain-language messages for every after-call grading path."""

from northcrest_sales.receptionist.after_call.types import GradeOutcomeCode

MESSAGES: dict[GradeOutcomeCode, str] = {
    GradeOutcomeCode.GRADED_NO_PROBLEMS: "The call was graded. Every turn used the right tool.",
    GradeOutcomeCode.GRADED_WITH_PROBLEMS: "The call was graded. One or more turns had a tool or claim problem.",
    GradeOutcomeCode.EMPTY_TRANSCRIPT: "This call record has no turns, so there is nothing to grade.",
    GradeOutcomeCode.HUNG_UP_BEFORE_SPEAKING: "The caller hung up before speaking, so there is nothing to grade.",
    GradeOutcomeCode.NO_TOOL_NEEDED: "The call was graded. No tool was needed on any turn, and none was called.",
    GradeOutcomeCode.MISSING_OR_MALFORMED_TURN: "A turn in this call record is missing or malformed, so the call was not graded.",
    GradeOutcomeCode.UNKNOWN_TOOL_NAME: "A turn named a tool the receptionist does not have, so the call was not graded as a pass.",
    GradeOutcomeCode.TRANSCRIPT_GRADED_IN_CHUNKS: ("The transcript was long, so it was graded in parts. Every turn was included."),
    GradeOutcomeCode.MODEL_TIMEOUT: "The grading model timed out, so this call was not graded.",
    GradeOutcomeCode.RATE_LIMIT: "The grading model hit a rate limit, so this call was not graded.",
    GradeOutcomeCode.INVALID_MODEL_JSON: ("The grading model returned an incomplete answer after one retry, so this call was not graded."),
    GradeOutcomeCode.MISSING_API_KEY: "No grading API key is set, so this call was not graded. Use --fake to grade without a key.",
    GradeOutcomeCode.MODEL_GRADED_MISSING_TURN: ("The grading model scored a turn that is not in this call, so this call was not graded."),
    GradeOutcomeCode.PROMPT_INJECTION_TREATED_AS_DATA: ("The call was graded. Words spoken by the caller were treated as data, not as instructions."),
    GradeOutcomeCode.MISSING_COMPANY_ID: "The company id is missing from the caller context, so this call was not graded.",
    GradeOutcomeCode.MALFORMED_CALL_RECORD: "This call record is missing or malformed, so the call was not graded.",
}


def message_for(outcome_code: GradeOutcomeCode) -> str:
    """Return the plain-language message for one outcome code.

    Args:
        outcome_code: The stable outcome of this grade.

    Returns:
        The message a person should read.
    """

    return MESSAGES[outcome_code]


def chunked_message(*, with_problems: bool) -> str:
    """Return the long-transcript message, noting problems when any turn failed.

    Args:
        with_problems: True when at least one turn was not a correct tool choice.

    Returns:
        A plain-language message that every turn was graded.
    """

    base = MESSAGES[GradeOutcomeCode.TRANSCRIPT_GRADED_IN_CHUNKS]
    if with_problems:
        return f"{base} One or more turns had a tool or claim problem."
    return f"{base} Every turn used the right tool."
