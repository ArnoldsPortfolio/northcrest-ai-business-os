"""Measure how often the grader matches the labelled receptionist calls."""

from __future__ import annotations

from dataclasses import dataclass

from northcrest_sales.receptionist.after_call.grade import grade_receptionist_tool_choices_after_call
from northcrest_sales.receptionist.after_call.labels import labelled_receptionist_calls
from northcrest_sales.receptionist.after_call.port import AfterCallGraderModelPort
from northcrest_sales.receptionist.after_call.types import GradeCallContext


@dataclass(frozen=True)
class AgreementScore:
    """How often labelled turns matched the grader."""

    calls: int
    turns: int
    matches: int
    agreement: float
    live_accuracy_measured: bool
    note: str


def measure_grader_agreement_with_labels(
    model: AfterCallGraderModelPort,
    context: GradeCallContext,
    *,
    live_accuracy_measured: bool,
) -> AgreementScore:
    """Grade the labelled calls and compare each turn with its label.

    Args:
        model: The grading model port.
        context: Trusted company context.
        live_accuracy_measured: True only when a live model actually ran.

    Returns:
        Match counts and a note about live accuracy.
    """

    matches = 0
    turns = 0
    calls = labelled_receptionist_calls()
    for labelled in calls:
        result = grade_receptionist_tool_choices_after_call(labelled.record, context, model)
        by_index = {grade.turn_index: grade.verdict for grade in result.turn_grades}
        for expected in labelled.expected:
            turns += 1
            if by_index.get(expected.turn_index) is expected.verdict:
                matches += 1
    agreement = (matches / turns) if turns else 0.0
    note = (
        "Live model accuracy was measured on the labelled set."
        if live_accuracy_measured
        else "Live accuracy is unmeasured. This agreement score used a fake grading model only."
    )
    return AgreementScore(
        calls=len(calls),
        turns=turns,
        matches=matches,
        agreement=agreement,
        live_accuracy_measured=live_accuracy_measured,
        note=note,
    )
