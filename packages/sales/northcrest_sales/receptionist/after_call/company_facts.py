"""Grade side questions against company facts supplied to the grader."""

from __future__ import annotations

import re

from northcrest_sales.receptionist.after_call.types import CallTurnRecord, DeterministicTurnFinding, GradeCallContext, TurnVerdict
from northcrest_sales.receptionist.company import ASK_ZIP, UNKNOWN_AREA, UNKNOWN_FEE, UNKNOWN_HOURS, CompanySettings, FactDesk

_CLOCK = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", re.I)
_FEE = re.compile(r"\$\s*\d+(?:\.\d{2})?|\b\d+(?:\.\d{2})?\s*(?:dollars|bucks)\b", re.I)
_FEE_AMOUNT = re.compile(r"\$\s*(\d+(?:\.\d{2})?)|\b(\d+(?:\.\d{2})?)\s*(?:dollars|bucks)\b", re.I)
_FEE_ASK = (
    "visit fee",
    "trip charge",
    "service charge",
    "diagnostic charge",
    "charge for a visit",
    "cost to come out",
    "how much do you charge",
    "how much is a visit",
    "what do you charge",
    "what is the charge",
    "what's the charge",
)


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
    area_finding = service_area_claim_finding(turn, settings)
    if area_finding is not None:
        return area_finding
    fee_finding = _fee_question_finding(turn, settings)
    if fee_finding is not None:
        return fee_finding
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


_ZIP = re.compile(r"\b\d{5}\b")
_COVERED_CLAIM = re.compile(r"\b(we (?:do )?cover|we (?:do )?serve|in (?:our|the) (?:service )?area|yes)\b", re.I)
_NOT_COVERED_CLAIM = re.compile(r"\b(do not cover|don't cover|do not serve|don't serve|outside|not in)\b", re.I)


def named_zip_codes(text: str) -> tuple[str, ...]:
    """Return five-digit ZIP codes named in text.

    Args:
        text: Caller or reply text.

    Returns:
        ZIP codes in the order they appear.
    """

    return tuple(_ZIP.findall(str(text or "")))


def service_area_claim_finding(turn: CallTurnRecord, settings: CompanySettings) -> DeterministicTurnFinding | None:
    """Decide a ZIP service-area claim from the supplied company ZIP list.

    Args:
        turn: One finished receptionist turn.
        settings: Company settings supplied to the grader.

    Returns:
        A correct or unsupported-claim finding, or none when ZIP data was not supplied
        or no ZIP was named.
    """

    if not settings.service_zips:
        return None
    zips = named_zip_codes(turn.caller_text) + named_zip_codes(turn.reply_text)
    if not zips:
        return None
    zip_code = zips[0]
    claim = _reply_area_claim(turn.reply_text)
    if claim is None:
        return None
    covered = zip_code in settings.service_zips
    if claim is True and covered:
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply matched the supplied service ZIP list.",
        )
    if claim is False and not covered:
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply matched the supplied service ZIP list.",
        )
    return DeterministicTurnFinding(
        turn.turn_index,
        TurnVerdict.UNSUPPORTED_CLAIM,
        "",
        "The reply claimed a service area that the supplied ZIP list does not support.",
    )


def _reply_area_claim(reply_text: str) -> bool | None:
    """Return True for a covered claim, False for a not-covered claim, or none.

    Args:
        reply_text: The receptionist reply.

    Returns:
        The claim direction, or none when the reply does not claim coverage.
    """

    reply = str(reply_text or "")
    if reply.strip().endswith("?"):
        return None
    if _NOT_COVERED_CLAIM.search(reply):
        return False
    if _COVERED_CLAIM.search(reply):
        return True
    return None


def asks_company_fee(caller_text: str) -> bool:
    """Return True when the caller asked about the company's fee or charge.

    Args:
        caller_text: The words the caller spoke.

    Returns:
        True when this is a fee question rather than a quote request.
    """

    low = str(caller_text or "").lower()
    if "quote" in low or "estimate" in low:
        return False
    if any(phrase in low for phrase in _FEE_ASK):
        return True
    return "charge" in low or ("cost" in low and "come out" in low) or ("fee" in low and "visit" in low)


def _fee_question_finding(turn: CallTurnRecord, settings: CompanySettings) -> DeterministicTurnFinding | None:
    """Grade a fee question against the supplied company fee.

    Args:
        turn: One finished receptionist turn.
        settings: Company settings supplied to the grader.

    Returns:
        A correct or unsupported-claim finding, or none.
    """

    if not asks_company_fee(turn.caller_text):
        return None
    reply_amounts = _fee_amounts(turn.reply_text)
    if not settings.visit_fee:
        if reply_amounts or _FEE.search(turn.reply_text):
            return DeterministicTurnFinding(
                turn.turn_index,
                TurnVerdict.UNSUPPORTED_CLAIM,
                "",
                "The reply stated a fee that was not supplied to the grader.",
            )
        return None
    supplied = _fee_amounts(settings.visit_fee)
    if not supplied:
        supplied = {settings.visit_fee.lower()}
    if reply_amounts and supplied and reply_amounts <= supplied:
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply matched the company fee supplied to the grader.",
        )
    if settings.visit_fee.lower() in turn.reply_text.lower():
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply matched the company fee supplied to the grader.",
        )
    if reply_amounts and not reply_amounts <= supplied:
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.UNSUPPORTED_CLAIM,
            "",
            "The reply stated a fee that does not match the supplied company fee.",
        )
    return None


def _fee_amounts(text: str) -> set[str]:
    """Extract fee amounts from text.

    Args:
        text: Caller, reply, or configured fee text.

    Returns:
        Normalized amount strings.
    """

    found: set[str] = set()
    for match in _FEE_AMOUNT.finditer(str(text or "")):
        amount = match.group(1) or match.group(2)
        if amount:
            found.add(amount)
    if not found:
        digits = re.findall(r"\d+(?:\.\d{2})?", str(text or ""))
        found.update(digits)
    return found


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
    return any(phrase in low for phrase in ("we are open", "we're open", "our hours", "visit fee", "trip charge", "service area"))
