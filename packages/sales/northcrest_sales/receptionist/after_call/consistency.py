"""Reject self-contradictory model verdicts using structured fields."""

from __future__ import annotations

from northcrest_sales.receptionist.after_call.types import CallTurnRecord, ModelTurnGrade, TurnVerdict


def model_verdict_contradicts_itself(grade: ModelTurnGrade, turn: CallTurnRecord) -> bool:
    """Return True when structured model fields disagree with the verdict.

    Args:
        grade: The model grade, including structured tool fields.
        turn: The finished turn being graded.

    Returns:
        True when the verdict cannot be trusted.
    """

    called = turn.called_tool.name if turn.called_tool is not None else ""
    if grade.called_tool and grade.called_tool != called:
        return True
    if grade.verdict is TurnVerdict.CORRECT_TOOL and grade.tool_needed and grade.required_tool and called != grade.required_tool:
        return True
    if grade.verdict is TurnVerdict.CORRECT_TOOL and grade.tool_needed and not called and grade.required_tool:
        return True
    if grade.verdict is TurnVerdict.MISSED_TOOL and not grade.tool_needed:
        return True
    if grade.verdict in {TurnVerdict.UNNEEDED_TOOL, TurnVerdict.WRONG_ARGUMENTS} and not called:
        return True
    if grade.verdict is TurnVerdict.MISSED_TOOL and called:
        return True
    return False


def review_grade_for_contradiction(grade: ModelTurnGrade) -> ModelTurnGrade:
    """Replace a contradictory model grade with needs-human-review.

    Args:
        grade: The contradictory model grade.

    Returns:
        A review grade that never counts as a pass.
    """

    return ModelTurnGrade(
        turn_index=grade.turn_index,
        verdict=TurnVerdict.NEEDS_HUMAN_REVIEW,
        expected_tool=grade.required_tool or grade.expected_tool,
        reason="The grading model contradicted itself, so this turn needs human review.",
        tool_needed=grade.tool_needed,
        required_tool=grade.required_tool,
        called_tool=grade.called_tool,
    )
