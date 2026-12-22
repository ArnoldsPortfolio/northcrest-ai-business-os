"""Grade side questions against company facts supplied to the grader."""

from __future__ import annotations

import re

from northcrest_sales.receptionist.after_call.types import CallTurnRecord, DeterministicTurnFinding, GradeCallContext, TurnVerdict
from northcrest_sales.receptionist.company import ASK_ZIP, UNKNOWN_AREA, UNKNOWN_FEE, UNKNOWN_HOURS, CompanySettings, FactDesk

_CLOCK = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", re.I)
_FEE = re.compile(r"\$\s*\d+|\b\d+\s*(?:dollars|bucks)\b", re.I)


def company_settings_from_context(context: GradeCallContext) -> CompanySettings:
    """Build company settings from trusted grading context.

    Args:
        context: Trusted grading context, including any supplied company facts.

    Returns:
        Company settings the fact desk can read.
    """

    return CompanySettings(
        hours=str(context.hours or "").strip(),
        visit_fee=str(context.visit_fee or "").strip(),
        service_zips=frozenset(str(item).strip() for item in context.service_zips if str(item).strip()),
    )


def company_facts_payload(context: GradeCallContext) -> dict[str, object]:
    """Return the company facts that may be sent to the grading model.

    Args:
        context: Trusted grading context.

    Returns:
        Hours, visit fee, and service ZIP codes. Empty values stay empty.
    """

    settings = company_settings_from_context(context)
    return {
        "hours": settings.hours,
        "visit_fee": settings.visit_fee,
        "service_zips": sorted(settings.service_zips),
    }


def company_fact_finding(turn: CallTurnRecord, context: GradeCallContext) -> DeterministicTurnFinding | None:
    """Decide a side question from company facts supplied to the grader.

    Args:
        turn: One finished receptionist turn.
        context: Trusted grading context with optional company facts.

    Returns:
        A correct or unsupported-claim finding, or none when this is not a side question.
    """

    settings = company_settings_from_context(context)
    expected = FactDesk().answer(turn.caller_text, settings)
    if not expected or expected == ASK_ZIP:
        return None
    if expected in {UNKNOWN_HOURS, UNKNOWN_FEE, UNKNOWN_AREA}:
        if _reply_states_company_fact(turn.reply_text):
            return DeterministicTurnFinding(
                turn.turn_index,
                TurnVerdict.UNSUPPORTED_CLAIM,
                "",
                "The reply stated a company fact that was not supplied to the grader.",
            )
        return None
    if _reply_matches_supplied_fact(turn.reply_text, expected, settings):
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply matched the company fact supplied to the grader.",
        )
    return None


def _reply_matches_supplied_fact(reply_text: str, expected: str, settings: CompanySettings) -> bool:
    """Return True when the reply contains the supplied company fact.

    Args:
        reply_text: The receptionist reply.
        expected: The fact-desk answer.
        settings: Supplied company settings.

    Returns:
        True when the reply matches the supplied fact.
    """

    reply = str(reply_text or "")
    if expected and expected.lower() in reply.lower():
        return True
    if settings.hours and settings.hours.lower() in reply.lower():
        return True
    if settings.visit_fee and settings.visit_fee.lower() in reply.lower():
        return True
    return False


def _reply_states_company_fact(reply_text: str) -> bool:
    """Return True when the reply states hours, a fee, or a service-area result.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply asserts a company fact.
    """

    reply = str(reply_text or "")
    low = reply.lower()
    if _CLOCK.search(reply) or _FEE.search(reply):
        return True
    return any(phrase in low for phrase in ("we are open", "we're open", "our hours", "visit fee", "service area"))
