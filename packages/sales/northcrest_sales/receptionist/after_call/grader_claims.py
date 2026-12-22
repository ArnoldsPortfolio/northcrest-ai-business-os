"""Grader-only claim checks. Live ClaimGuard stays unchanged."""

from __future__ import annotations

import re

from northcrest_sales.receptionist.after_call.company_facts import (
    _fee_amounts,
    named_zip_codes,
    service_area_claim_finding,
)
from northcrest_sales.receptionist.after_call.types import CallTurnRecord, DeterministicTurnFinding, GradeCallContext, TurnVerdict
from northcrest_sales.receptionist.company import CompanySettings
from northcrest_sales.receptionist.guards import ClaimGuard

_CLAIMS = ClaimGuard()
_SAVED_MESSAGE = re.compile(
    r"\b((?:callback |call-back )?message (?:is |was )?saved|saved (?:your |the )?(?:callback |call-back )?message|"
    r"i(?:'ve| have) saved (?:your |the )?(?:callback|message))\b",
    re.I,
)


def grader_claim_finding(
    turn: CallTurnRecord,
    context: GradeCallContext | None,
) -> DeterministicTurnFinding | None:
    """Flag a claim the structured call facts do not support.

    Live ClaimGuard is not changed. This check is local to the grader.

    Args:
        turn: One finished receptionist turn.
        context: Trusted grading context with optional company facts.

    Returns:
        An unsupported-claim finding, or none.
    """

    settings = _settings(context)
    area = service_area_claim_finding(turn, settings) if settings.service_zips else None
    if area is not None and area.verdict is TurnVerdict.UNSUPPORTED_CLAIM:
        return area
    if area is not None and area.verdict is TurnVerdict.CORRECT_TOOL:
        return None
    if _published_fee_supports_reply(turn.reply_text, settings.visit_fee):
        return None
    if _saved_message_claim(turn) and not _message_saved(turn):
        return DeterministicTurnFinding(
            turn.turn_index,
            TurnVerdict.UNSUPPORTED_CLAIM,
            "",
            "The reply claimed a saved message, and take_message did not succeed.",
        )
    checked = _CLAIMS.check(turn.reply_text, _claim_rows_for_grader(turn))
    if checked.allowed:
        return None
    if checked.reason == "invented saved detail" and not _saved_message_claim(turn):
        return None
    if checked.reason == "invented service area" and settings.service_zips and named_zip_codes(turn.caller_text + " " + turn.reply_text):
        return None
    expected = turn.called_tool.name if turn.called_tool is not None else ""
    return DeterministicTurnFinding(
        turn.turn_index,
        TurnVerdict.UNSUPPORTED_CLAIM,
        expected,
        checked.reason or "The reply claimed a fact no tool returned.",
    )


def _settings(context: GradeCallContext | None) -> CompanySettings:
    """Build company settings from grader context.

    Args:
        context: Trusted grading context, if any.

    Returns:
        Company settings. Missing context means no supplied facts.
    """

    if context is None:
        return CompanySettings()
    return CompanySettings(
        hours=str(context.hours or "").strip(),
        visit_fee=str(context.visit_fee or "").strip(),
        service_zips=frozenset(str(item).strip() for item in context.service_zips if str(item).strip()),
    )


def _published_fee_supports_reply(reply_text: str, visit_fee: str) -> bool:
    """Return True when the reply states the published visit fee.

    Args:
        reply_text: The receptionist reply.
        visit_fee: The supplied company visit fee.

    Returns:
        True when the stated amount matches the published fee.
    """

    if not visit_fee:
        return False
    supplied = _fee_amounts(visit_fee)
    stated = _fee_amounts(reply_text)
    return bool(supplied and stated and stated <= supplied)


def _saved_message_claim(turn: CallTurnRecord) -> bool:
    """Return True when the reply claims a callback message was saved.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when the reply claims a saved message or callback.
    """

    return _SAVED_MESSAGE.search(turn.reply_text or "") is not None


def _message_saved(turn: CallTurnRecord) -> bool:
    """Return True when take_message succeeded on this turn.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when the message tool saved the callback.
    """

    if turn.called_tool is None or turn.called_tool.name != "take_message" or turn.tool_result is None:
        return False
    return turn.tool_result.ok is not False and turn.tool_result.status in {"", "message_taken", "saved", "ok"}


def _claim_rows_for_grader(turn: CallTurnRecord) -> list[dict[str, object]]:
    """Build ClaimGuard rows from this turn's tool result.

    Args:
        turn: One finished receptionist turn.

    Returns:
        Zero or one tool-result rows.
    """

    result = turn.tool_result
    if result is None:
        return []
    row: dict[str, object] = {
        "ok": result.ok,
        "status": result.status,
        "confirmed": result.confirmed,
        "booked": result.booked,
        "saved": result.status == "message_taken" or "saved" in result.summary,
        "transferred": result.status == "answered",
        "price": result.price,
        "fee": result.price,
        "arrival": result.arrival,
        "arrive_at": result.arrival,
    }
    if result.in_area is not None:
        row["in_area"] = result.in_area
    return [row]
