"""Command-line grader for a finished receptionist call record."""

from __future__ import annotations

import argparse
import json
import os
import sys
from importlib.resources import files

from northcrest_sales.receptionist.after_call.agreement import measure_grader_agreement_with_labels
from northcrest_sales.receptionist.after_call.errors import GraderMissingApiKeyError
from northcrest_sales.receptionist.after_call.fake_model import FakeAfterCallGraderModel
from northcrest_sales.receptionist.after_call.grade import grade_receptionist_tool_choices_after_call
from northcrest_sales.receptionist.after_call.messages import message_for
from northcrest_sales.receptionist.after_call.parse import parse_finished_call_record_json
from northcrest_sales.receptionist.after_call.port import AfterCallGraderModelPort
from northcrest_sales.receptionist.after_call.types import AfterCallGradeResult, GradeCallContext, GradeOutcomeCode
from northcrest_sales.receptionist.models import DEFAULT_RECEPTIONIST_MODEL, resolve_receptionist_model


def main(argv: list[str] | None = None) -> int:
    """Read a call record, grade it, and print the plain-language message.

    Args:
        argv: Optional argument list. Defaults to process arguments.

    Returns:
        0 when the call was graded and passed.
        1 when the call was graded and did not pass.
        2 when the call could not be graded.
    """

    args = _parse_args(argv)
    context = GradeCallContext(company_id=str(args.company_id or "").strip())
    model, live = _model_from_args(args)
    if isinstance(model, AfterCallGradeResult):
        print(model.message)
        return 2
    if args.measure_labels:
        return _print_agreement(model, context, live_accuracy_measured=live)
    raw = _read_call_json(args)
    if raw is None:
        print(message_for(GradeOutcomeCode.MISSING_CALL_RECORD_FILE))
        return 2
    parsed = parse_finished_call_record_json(raw)
    if parsed.record is None:
        print(parsed.message)
        return 2
    result = grade_receptionist_tool_choices_after_call(parsed.record, _context_with_company_facts(context, raw), model)
    _print_result(result)
    return _exit_code(result)


def _context_with_company_facts(context: GradeCallContext, raw_json: str) -> GradeCallContext:
    """Copy optional company facts from the call file into trusted context.

    The company id stays the value from --company-id.

    Args:
        context: Context that already has the trusted company id.
        raw_json: The call record JSON.

    Returns:
        Context with hours, visit fee, and service ZIP codes when the file supplied them.
    """

    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError:
        return context
    if not isinstance(payload, dict):
        return context
    facts = payload.get("company_facts")
    if not isinstance(facts, dict):
        return context
    zips = facts.get("service_zips") or ()
    if not isinstance(zips, (list, tuple)):
        zips = ()
    return GradeCallContext(
        company_id=context.company_id,
        hours=str(facts.get("hours") or "").strip(),
        visit_fee=str(facts.get("visit_fee") or "").strip(),
        service_zips=tuple(str(item).strip() for item in zips if str(item).strip()),
    )


def grader_model_from_env(environ: dict[str, str] | None = None) -> str:
    """Read the grading model name, defaulting to the receptionist default.

    Args:
        environ: Optional environment mapping. Defaults to the process environment.

    Returns:
        A catalog model name.

    Raises:
        UnknownReceptionistModel: The configured name is not allowed.
    """

    env = environ if environ is not None else dict(os.environ)
    raw = str(env.get("RECEPTIONIST_GRADER_MODEL") or env.get("RECEPTIONIST_MODEL") or "").strip()
    chosen = raw or DEFAULT_RECEPTIONIST_MODEL
    return resolve_receptionist_model(chosen).name


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional argument list.

    Returns:
        The parsed arguments.
    """

    parser = argparse.ArgumentParser(
        description=("Grade receptionist tool choices after a call ends. Exit 0: graded and passed. Exit 1: graded and did not pass. Exit 2: could not grade.")
    )
    parser.add_argument("call_record", nargs="?", default="", help="Path to a finished call record JSON file.")
    parser.add_argument("--company-id", required=True, help="Company id from caller context, never from the transcript.")
    parser.add_argument("--fake", action="store_true", help="Use the in-process fake model. No API key.")
    parser.add_argument("--sample", action="store_true", help="Grade the fictional sample call.")
    parser.add_argument("--measure-labels", action="store_true", help="Score the labelled fictional calls.")
    parser.add_argument("--model", default="", help="Override RECEPTIONIST_GRADER_MODEL.")
    return parser.parse_args(argv)


def _model_from_args(args: argparse.Namespace) -> tuple[AfterCallGraderModelPort | AfterCallGradeResult, bool]:
    """Build the fake or live grading model.

    Args:
        args: Parsed CLI arguments.

    Returns:
        The model and whether it is live, or a missing-key result.
    """

    if args.fake:
        return FakeAfterCallGraderModel(), False
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        failed = AfterCallGradeResult(
            outcome_code=GradeOutcomeCode.MISSING_API_KEY,
            message=message_for(GradeOutcomeCode.MISSING_API_KEY),
            company_id=str(args.company_id or ""),
            call_id="",
            turn_grades=(),
            score=None,
            graded=False,
            passed=False,
            graded_in_chunks=False,
            treated_caller_words_as_data=False,
        )
        return failed, False
    from northcrest_adapters.openai_after_call_grader import build_after_call_grader

    model_name = str(args.model or "").strip() or grader_model_from_env()
    try:
        return build_after_call_grader(key, model_name), True
    except GraderMissingApiKeyError:
        failed = AfterCallGradeResult(
            outcome_code=GradeOutcomeCode.MISSING_API_KEY,
            message=message_for(GradeOutcomeCode.MISSING_API_KEY),
            company_id=str(args.company_id or ""),
            call_id="",
            turn_grades=(),
            score=None,
            graded=False,
            passed=False,
            graded_in_chunks=False,
            treated_caller_words_as_data=False,
        )
        return failed, False


def _read_call_json(args: argparse.Namespace) -> str | None:
    """Read the sample or the given call record file.

    Args:
        args: Parsed CLI arguments.

    Returns:
        The JSON text, an empty string when no path was given, or none when the file cannot be read.
    """

    if args.sample:
        return files("northcrest_sales.receptionist.after_call").joinpath("sample_call.json").read_text(encoding="utf-8")
    path = str(args.call_record or "").strip()
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def _exit_code(result: AfterCallGradeResult) -> int:
    """Map a grade result to a documented CLI exit code.

    Args:
        result: The typed grade result.

    Returns:
        0 for a pass, 1 for a graded call that did not pass, 2 when grading failed.
    """

    if not result.graded:
        return 2
    if result.passed:
        return 0
    return 1


def _print_result(result: AfterCallGradeResult) -> None:
    """Print the message, outcome code, and per-turn grades.

    Args:
        result: The typed grade result.
    """

    print(result.message)
    print(f"outcome: {result.outcome_code.value}")
    print(f"passed: {'yes' if result.passed else 'no'}")
    if result.score is not None:
        print(
            "score: "
            f"{result.score.overall:.2f} "
            f"correct={result.score.correct_tool} "
            f"wrong={result.score.wrong_tool} "
            f"missed={result.score.missed_tool} "
            f"unneeded={result.score.unneeded_tool} "
            f"arguments={result.score.wrong_arguments} "
            f"claims={result.score.unsupported_claim} "
            f"unsure={result.score.unsure}"
        )
    for grade in result.turn_grades:
        expected = grade.expected_tool or "none"
        print(f"turn {grade.turn_index}: {grade.verdict.value}; expected {expected}; {grade.reason}")


def _print_agreement(model: AfterCallGraderModelPort, context: GradeCallContext, live_accuracy_measured: bool) -> int:
    """Print labelled-set agreement.

    Args:
        model: The grading model.
        context: Trusted company context.
        live_accuracy_measured: True when a live model ran.

    Returns:
        Always 0 after printing.
    """

    score = measure_grader_agreement_with_labels(model, context, live_accuracy_measured=live_accuracy_measured)
    print(score.note)
    print(f"labelled agreement: {score.matches}/{score.turns} turns across {score.calls} calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
