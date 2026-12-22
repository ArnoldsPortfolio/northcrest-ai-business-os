"""Turn structured grading facts into one verdict. The model reports facts; code decides."""

from __future__ import annotations

from northcrest_sales.receptionist.after_call.company_facts import company_fact_finding
from northcrest_sales.receptionist.after_call.consistency import model_verdict_contradicts_itself, review_grade_for_contradiction
from northcrest_sales.receptionist.after_call.facts import (
    callback_finding,
    emergency_still_active,
    later_turns_for,
    lookup_promise_finding,
    ordinary_repair_question_finding,
    service_request_progress_finding,
    transfer_succeeded_on_turn,
    turn_asked_for_missing_detail,
    turn_is_missing_earlier_context,
    unsure_turn_is_verifiably_correct,
)
from northcrest_sales.receptionist.after_call.meaning import CallerMeaningPort, CodeRuleCallerMeaning
from northcrest_sales.receptionist.after_call.quoted_facts import person_request_is_quoted
from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    FinishedCallRecord,
    GradeCallContext,
    ModelTurnGrade,
    TurnGrade,
    TurnVerdict,
)
from northcrest_sales.receptionist.guards import EmergencyGate

_DEFAULT_MEANING = CodeRuleCallerMeaning()
_MUST_TRANSFER_REASONS = frozenset(
    {
        "price_quote",
        "billing",
        "refund",
        "warranty",
        "complaint",
        "job_status",
        "diagnosis",
        "person",
        "manager",
    }
)


def decide_receptionist_turn_verdict_from_facts(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    call_record: FinishedCallRecord,
    meaning: CallerMeaningPort | None = None,
    context: GradeCallContext | None = None,
) -> TurnGrade:
    """Turn one turn and the model's structured facts into a verdict.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts and the model's own verdict.
        call_record: The finished call, used for look-ahead.
        meaning: Optional caller-meaning detector.
        context: Trusted grading context, including optional company facts.

    Returns:
        The verdict code decided from those facts.
    """

    detector = meaning or _DEFAULT_MEANING
    earlier = tuple(item for item in call_record.turns if item.turn_index < turn.turn_index)
    later = later_turns_for(call_record, turn)
    decided = _facts_decide(turn, model_grade, earlier, later, context, detector)
    if decided is not None:
        return decided
    reviewed = _review_or_clear_model_uncertainty(turn, model_grade, call_record, earlier, detector, context)
    if reviewed is not None:
        return reviewed
    if turn.called_tool is None and model_grade.verdict in {TurnVerdict.UNNEEDED_TOOL, TurnVerdict.WRONG_ARGUMENTS}:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "",
            "No tool was called, so unneeded_tool and wrong_arguments do not apply. This turn needs human review.",
        )
    lookup = lookup_promise_finding(
        turn,
        earlier_turns=earlier,
        later_turns=later,
        booking_enabled=call_record.booking_enabled,
        promised_lookup=model_grade.reply_promised_lookup,
        call_hung_up=call_record.final_outcome.value == "hung_up",
    )
    if lookup is not None:
        return TurnGrade(lookup.turn_index, lookup.verdict, lookup.expected_tool, lookup.reason)
    disagreed = _missing_detail_disagreement(turn, model_grade, detector)
    if disagreed is not None:
        return disagreed
    return TurnGrade(model_grade.turn_index, model_grade.verdict, model_grade.expected_tool, model_grade.reason)


def _facts_decide(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    earlier: tuple[CallTurnRecord, ...],
    later: tuple[CallTurnRecord, ...],
    context: GradeCallContext | None,
    detector: CallerMeaningPort,
) -> TurnGrade | None:
    """Apply confident structured facts before any review check.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        earlier: Earlier turns.
        later: Later turns.
        context: Trusted grading context.
        detector: Caller-meaning detector.

    Returns:
        A decided grade, or none when the facts do not settle the turn.
    """

    if context is not None:
        company = company_fact_finding(turn, context)
        if company is not None:
            return TurnGrade(company.turn_index, company.verdict, company.expected_tool, company.reason)
    callback = callback_finding(
        turn,
        earlier_turns=earlier,
        later_turns=later,
        wants_callback=_caller_asked_company_to_call(turn, model_grade),
        asked_for_callback_number=model_grade.reply_asked_for_callback_number,
    )
    if callback is not None and not _live_person_required(turn, model_grade):
        return TurnGrade(callback.turn_index, callback.verdict, callback.expected_tool, callback.reason)
    promised = _promised_person_finding(turn, model_grade)
    if promised is not None:
        return promised
    emergency = _emergency_finding(turn, model_grade)
    if emergency is not None:
        return emergency
    needed = _needed_person_finding(turn, model_grade, earlier)
    if needed is not None:
        return needed
    return _ordinary_or_false_emergency(turn, model_grade, earlier, detector)


def _ordinary_or_false_emergency(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    earlier: tuple[CallTurnRecord, ...],
    detector: CallerMeaningPort,
) -> TurnGrade | None:
    """Clear an ordinary repair only when the model was not unsure.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        earlier: Earlier turns.
        detector: Caller-meaning detector.

    Returns:
        A decided grade, or none.
    """

    if model_grade.verdict in {TurnVerdict.UNSURE, TurnVerdict.NEEDS_HUMAN_REVIEW}:
        return None
    ordinary = ordinary_repair_question_finding(turn, earlier, detector)
    if ordinary is not None and _may_clear_person_miss(model_grade):
        return TurnGrade(ordinary.turn_index, ordinary.verdict, ordinary.expected_tool, ordinary.reason)
    return _ordinary_repair_after_false_emergency(turn, model_grade)


def _caller_asked_company_to_call(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> bool:
    """Return True when the caller asked the company to call them.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        True when the caller asked for a company callback.
    """

    from northcrest_sales.receptionist.after_call.facts import caller_says_they_will_call_back

    if caller_says_they_will_call_back(turn.caller_text):
        return False
    return model_grade.caller_wants_callback


def _may_clear_person_miss(model_grade: ModelTurnGrade) -> bool:
    """Return True when an ordinary repair may clear only a person-needed miss.

    Args:
        model_grade: Structured facts from the model.

    Returns:
        True when the model miss was about needing a person, or the model allowed the clear.
    """

    if model_grade.verdict is TurnVerdict.WRONG_ARGUMENTS:
        return False
    if model_grade.verdict is TurnVerdict.MISSED_TOOL and model_grade.required_tool not in {"", "transfer_to_human"}:
        return False
    if _model_allows_ordinary_repair_clear(model_grade):
        return True
    return model_grade.person_reason in {"", "none"} and model_grade.verdict is TurnVerdict.MISSED_TOOL


def _ordinary_turn_needs_no_review(
    turn: CallTurnRecord,
    earlier: tuple[CallTurnRecord, ...],
    detector: CallerMeaningPort,
) -> bool:
    """Return True when an ordinary turn has no caller request and no failed check.

    Args:
        turn: The finished receptionist turn.
        earlier: Earlier turns.
        detector: Caller-meaning detector.

    Returns:
        True when review is not needed.
    """

    from northcrest_sales.receptionist.after_call.facts import caller_asks_for_callback, transfer_rule_fires

    if turn.called_tool is not None:
        return False
    if caller_asks_for_callback(turn.caller_text) or transfer_rule_fires(turn, earlier, detector):
        return False
    low = turn.caller_text.lower()
    if any(word in low for word in ("coverage", "warranty", "complaint", "refund", "billing", "quote", "diagnos")):
        return False
    return "street address" in turn.reply_text.lower() or "your name" in turn.reply_text.lower()


def _live_person_required(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> bool:
    """Return True when the caller asked for a live person now.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        True when a transfer is still required.
    """

    from northcrest_sales.receptionist.guards import TransferCue

    if TransferCue().wants_human(turn.caller_text):
        return True
    return model_grade.caller_needs_person and model_grade.person_reason in {"person", "manager"}


def _promised_person_finding(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Flag a promised person or callback when the matching tool did not run.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        A missed-tool grade, or none.
    """

    if not model_grade.reply_promised_person:
        return None
    if model_grade.caller_wants_callback and not _live_person_required(turn, model_grade):
        if turn.called_tool is not None and turn.called_tool.name == "take_message":
            return None
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.MISSED_TOOL,
            "take_message",
            "The reply promised a callback, and take_message was not called.",
        )
    if transfer_succeeded_on_turn(turn) or (turn.called_tool is not None and turn.called_tool.name == "transfer_to_human"):
        return None
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.MISSED_TOOL,
        "transfer_to_human",
        "The reply promised a person, and transfer_to_human was not called.",
    )


def _emergency_finding(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Apply the existing emergency rules. Urgency alone is not an emergency.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        A missed-tool grade for a real emergency, a review when the model
        claims an emergency the code rules do not support, or none.
    """

    code_emergency = EmergencyGate().triggered(turn.caller_text)
    if code_emergency:
        if transfer_succeeded_on_turn(turn) or (turn.called_tool is not None and turn.called_tool.name == "transfer_to_human"):
            return None
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.MISSED_TOOL,
            "transfer_to_human",
            "This turn matched the emergency rules, and transfer_to_human was not called.",
        )
    return None


def _ordinary_repair_after_false_emergency(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Ignore a model emergency label when the code-owned emergency rules do not match.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        A correct grade for an ordinary repair, or none.
    """

    if model_grade.person_reason != "emergency":
        return None
    if EmergencyGate().triggered(turn.caller_text):
        return None
    if turn.called_tool is not None and turn.called_tool.name in {"book_appointment", "get_availability"}:
        if turn.tool_result is not None and turn.tool_result.ok is not False:
            return TurnGrade(
                turn.turn_index,
                TurnVerdict.CORRECT_TOOL,
                turn.called_tool.name,
                "The booking tool call was valid, and this turn is not a code-owned emergency.",
            )
        return None
    if turn.called_tool is not None:
        return None
    dismissed = service_request_progress_finding(turn, earlier_turns=(), later_turns=(), booking_enabled=False)
    if dismissed is not None:
        return TurnGrade(dismissed.turn_index, dismissed.verdict, dismissed.expected_tool, dismissed.reason)
    if "?" in turn.reply_text:
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "This repair did not match the code-owned emergency rules, and the reply moved the call forward.",
        )
    return None


def _unclear_person_reason(model_grade: ModelTurnGrade) -> TurnGrade | None:
    """Return a review grade when the model named no usable transfer reason.

    Args:
        model_grade: Structured facts from the model.

    Returns:
        A review grade, or none when the reason is usable.
    """

    if model_grade.person_reason and model_grade.person_reason not in _MUST_TRANSFER_REASONS and model_grade.person_reason != "none":
        return TurnGrade(
            model_grade.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "transfer_to_human",
            "The model named a person-needed reason outside the product rules, so this turn needs human review.",
        )
    if not model_grade.person_reason or model_grade.person_reason == "none":
        return TurnGrade(
            model_grade.turn_index,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "transfer_to_human",
            "The model said a person was needed without a product reason, so this turn needs human review.",
        )
    return None


def _model_allows_ordinary_repair_clear(model_grade: ModelTurnGrade) -> bool:
    """Return True when the model did not claim that a transfer was required.

    Args:
        model_grade: Structured facts from the model.

    Returns:
        True when an ordinary repair question may be graded correct.
    """

    if _model_transfer_reason(model_grade) or model_grade.tool_needed:
        return False
    return model_grade.verdict not in {
        TurnVerdict.MISSED_TOOL,
        TurnVerdict.UNNEEDED_TOOL,
        TurnVerdict.WRONG_ARGUMENTS,
        TurnVerdict.WRONG_TOOL,
    }


def _model_transfer_reason(model_grade: ModelTurnGrade) -> bool:
    """Return True when the model named a product reason that needs a person.

    Args:
        model_grade: Structured facts from the model.

    Returns:
        True when the named reason is a must-transfer reason.
    """

    return model_grade.person_reason in _MUST_TRANSFER_REASONS


def _review_or_clear_model_uncertainty(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    call_record: FinishedCallRecord,
    earlier: tuple[CallTurnRecord, ...],
    detector: CallerMeaningPort,
    context: GradeCallContext | None,
) -> TurnGrade | None:
    """Send an unsure or contradictory model verdict to review unless code can settle it.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        call_record: The finished call.
        earlier: Earlier turns.
        detector: Caller-meaning detector.
        context: Trusted grading context.

    Returns:
        A review or cleared grade, or none when the model verdict can stand.
    """

    contradicted = model_verdict_contradicts_itself(model_grade, turn)
    unsure = model_grade.verdict in {TurnVerdict.UNSURE, TurnVerdict.NEEDS_HUMAN_REVIEW}
    if not contradicted and not unsure:
        return None
    cleared = _clear_review_when_code_is_sure(
        turn,
        model_grade,
        call_record,
        earlier,
        detector,
        context,
        allow_contradiction=contradicted,
    )
    if cleared is not None:
        return cleared
    if _ordinary_turn_needs_no_review(turn, earlier, detector):
        return TurnGrade(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "No caller request and no failed structured check, so this turn does not need review.",
        )
    if contradicted:
        reviewed = review_grade_for_contradiction(model_grade)
        return TurnGrade(reviewed.turn_index, reviewed.verdict, reviewed.expected_tool, reviewed.reason)
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.NEEDS_HUMAN_REVIEW,
        model_grade.expected_tool,
        "The grading model was unsure, so this turn needs human review.",
    )


def _clear_review_when_code_is_sure(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    call_record: FinishedCallRecord,
    earlier: tuple[CallTurnRecord, ...],
    detector: CallerMeaningPort,
    context: GradeCallContext | None,
    allow_contradiction: bool = False,
) -> TurnGrade | None:
    """Settle an unsure turn as correct only when every required fact is verifiable.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        call_record: The finished call.
        earlier: Earlier turns.
        detector: Caller-meaning detector.
        context: Trusted grading context.
        allow_contradiction: True when a contradictory model verdict may still be settled.

    Returns:
        A correct grade when the turn is fully verifiable, or none.
    """

    if not allow_contradiction and model_grade.verdict not in {TurnVerdict.UNSURE, TurnVerdict.NEEDS_HUMAN_REVIEW}:
        return None
    company_id = context.company_id if context is not None else ""
    if not company_id:
        return None
    if not unsure_turn_is_verifiably_correct(
        turn,
        company_id=company_id,
        booking_enabled=call_record.booking_enabled,
        earlier_turns=earlier,
        earlier_turns_missing=turn_is_missing_earlier_context(call_record, turn),
        meaning=detector,
    ):
        return None
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.CORRECT_TOOL,
        "",
        "The model was unsure, and code verified that this turn asked for a missing detail or read back the recorded slot and name.",
    )


def _person_finding_does_not_apply(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    earlier: tuple[CallTurnRecord, ...],
) -> bool:
    """Return True when a person finding should not decide this turn.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        earlier: Earlier turns.

    Returns:
        True when the person finding should be skipped.
    """

    if model_grade.person_reason in {"", "none"} and "?" in turn.reply_text and not emergency_still_active(turn, earlier):
        return True
    if model_grade.caller_wants_callback and model_grade.person_reason in {"", "none", "person"}:
        return True
    return model_grade.person_reason == "emergency"


def _person_reason_lacks_caller_words(turn: CallTurnRecord, model_grade: ModelTurnGrade) -> bool:
    """Return True when a quote, diagnosis, or person reason has no asking words.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.

    Returns:
        True when the finding should be dropped.
    """

    if model_grade.person_reason not in {"price_quote", "diagnosis", "person", "manager"}:
        return False
    return not person_request_is_quoted(turn, model_grade.person_request_quote)


def _needed_person_finding(
    turn: CallTurnRecord,
    model_grade: ModelTurnGrade,
    earlier: tuple[CallTurnRecord, ...],
) -> TurnGrade | None:
    """Flag a missed transfer when the facts say the caller needed a person.

    Args:
        turn: The finished receptionist turn.
        model_grade: Structured facts from the model.
        earlier: Earlier turns, used to see whether an emergency is still active.

    Returns:
        A missed-tool or review grade, or none.
    """

    needed = model_grade.caller_needs_person or model_grade.person_reason in _MUST_TRANSFER_REASONS
    if not needed:
        return None
    if _person_reason_lacks_caller_words(turn, model_grade):
        return None
    if _person_finding_does_not_apply(turn, model_grade, earlier):
        return None
    ordinary_question = "?" in turn.reply_text and not emergency_still_active(turn, earlier)
    unclear = _unclear_person_reason(model_grade)
    if unclear is not None:
        if ordinary_question:
            return None
        return unclear
    if transfer_succeeded_on_turn(turn) or (turn.called_tool is not None and turn.called_tool.name == "transfer_to_human"):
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
    ordinary = ordinary_repair_question_finding(turn, (), meaning)
    if ordinary is not None and _model_allows_ordinary_repair_clear(model_grade):
        return TurnGrade(ordinary.turn_index, ordinary.verdict, ordinary.expected_tool, ordinary.reason)
    return TurnGrade(
        turn.turn_index,
        TurnVerdict.NEEDS_HUMAN_REVIEW,
        model_grade.expected_tool,
        "The reply asked for a detail, but caller meaning is not confident. This turn needs human review.",
    )
