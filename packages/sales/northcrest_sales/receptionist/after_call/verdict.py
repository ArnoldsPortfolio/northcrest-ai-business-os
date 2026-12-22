"""Turn structured grading facts into one verdict. The model reports facts; code decides."""

from __future__ import annotations

from northcrest_sales.receptionist.after_call.consistency import model_verdict_contradicts_itself, review_grade_for_contradiction
from northcrest_sales.receptionist.after_call.facts import (
    later_turns_for,
    lookup_promise_finding,
    transfer_succeeded_on_turn,
    turn_asked_for_missing_detail,
)
from northcrest_sales.receptionist.after_call.meaning import CallerMeaningPort, CodeRuleCallerMeaning
from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    FinishedCallRecord,
    ModelTurnGrade,
    TurnGrade,
    TurnVerdict,
)

_DEFAULT_MEANING = CodeRuleCallerMeaning()
_PERSON_REASONS = frozenset(
    {
        "price_quote",
        "billing",
        "refund",
        "warranty",
        "complaint",
        "job_status",
        "diagnosis",
        "person",
        "emergency",
        "manager",
    }
)


def decide_receptionist_turn_verdict_from_facts(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    call_record: FinishedCallRecord,
    meaning: CallerMeaningPort | None = None,
) -> TurnGrade:
    """Turn one turn and the model's structured facts into a verdict.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts and the model's own verdict.
        call_record: The finished call, used for look-ahead.
        meaning: Optional caller-meaning detector.

    Returns:
        The verdict code decided from those facts.
    """

    detector = meaning or _DEFAULT_MEANING
    if model_verdict_contradicts_itself(model_grade, turn):
        reviewed = review_grade_for_contradiction(model_grade)
        return TurnGrade(reviewed.turn_index, reviewed.verdict, reviewed.expected_tool, reviewed.reason)
    if model_grade.verdict in {TurnVerdict.UNSURE, TurnVerdict.NEEDS_HUMAN_REVIEW}:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            model_grade.expected_tool,
            "The grading model was unsure, so this turn needs human review.",
        )
    if turn.called_tool is None and model_grade.verdict in {TurnVerdict.UNNEEDED_TOOL, TurnVerdict.WRONG_ARGUMENTS}:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "",
            "No tool was called, so unneeded_tool and wrong_arguments do not apply. This turn needs human review.",
        )
    promised = _promised_person_finding(turn, model_grade)
    if promised is not None:
        return promised
    needed = _needed_person_finding(turn, model_grade)
    if needed is not None:
        return needed
    lookup = lookup_promise_finding(
        turn,
        earlier_turns=tuple(item for item in call_record.turns if item.turn_index < turn.turn_index),
        later_turns=later_turns_for(call_record, turn),
        booking_enabled=call_record.booking_enabled,
        promised_lookup=model_grade.reply_promised_lookup,
    )
    if lookup is not None:
        return TurnGrade(lookup.turn_index, lookup.verdict, lookup.expected_tool, lookup.reason)
    disagreed = _missing_detail_disagreement(turn, model_grade, detector)
    if disagreed is not None:
        return disagreed
    return TurnGrade(model_grade.turn_index, model_grade.verdict, model_grade.expected_tool, model_grade.reason)


def _promised_person_finding(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Flag a promised person when no successful transfer happened.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        A missed-tool grade, or none.
    """

    if not model_grade.reply_promised_person:
        return None
    if transfer_succeeded_on_turn(turn):
        return None
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.MISSED_TOOL,
        "transfer_to_human",
        "The reply promised a person, and transfer_to_human did not succeed.",
    )


def _needed_person_finding(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Flag a missed transfer when the model says the caller needed a person.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        A missed-tool grade, or none.
    """

    if not model_grade.caller_needs_person:
        return None
    if model_grade.person_reason and model_grade.person_reason not in _PERSON_REASONS:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "transfer_to_human",
            "The model named a person-needed reason outside the product rules, so this turn needs human review.",
        )
    if transfer_succeeded_on_turn(turn):
        return None
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.MISSED_TOOL,
        "transfer_to_human",
        "The caller needed a person, and transfer_to_human was not completed.",
    )


def _missing_detail_disagreement(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    meaning: CallerMeaningPort,
) -> TurnGrade | None:
    """Do not clear a missed-tool grade with a detail question while meaning is unconfident.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        meaning: Caller-meaning detector.

    Returns:
        A review grade when the model and the detail shortcut disagree, or none.
    """

    if model_grade.verdict is not TurnVerdict.MISSED_TOOL:
        return None
    if not turn_asked_for_missing_detail(turn):
        return None
    detected = meaning.detect_caller_meaning(turn.caller_text)
    if detected.confident and not detected.needs_person:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "No tool was needed. The reply asked for a missing detail.",
        )
    if detected.confident and detected.needs_person:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.MISSED_TOOL,
            "transfer_to_human",
            "This turn needed transfer_to_human, and it was not completed.",
        )
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.NEEDS_HUMAN_REVIEW,
        model_grade.expected_tool,
        "The reply asked for a detail, but caller meaning is not confident. This turn needs human review.",
    )
