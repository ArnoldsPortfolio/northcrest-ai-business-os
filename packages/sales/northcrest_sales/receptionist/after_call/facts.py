"""Deterministic after-call checks. The model does not decide these facts."""

from __future__ import annotations

from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    DeterministicTurnFinding,
    TurnVerdict,
)
from northcrest_sales.receptionist.guards import ArgumentGuard, ClaimGuard, ToolPermission, TransferCue
from northcrest_sales.receptionist.state_machine import SPECS
from northcrest_sales.receptionist.tools import ALL_TOOLS
from northcrest_sales.receptionist.transfer import JUDGMENT_PHRASES

_TOOLS = ToolPermission()
_ARGUMENTS = ArgumentGuard()
_CLAIMS = ClaimGuard()
_TRANSFER = TransferCue()


def deterministic_finding_for_turn(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Check allowed tools, arguments, booking confirmation, claims, and transfer cues.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A finding when code can decide the turn, or none when the model must judge.
    """

    unknown = _unknown_tool(turn)
    if unknown is not None:
        return unknown
    permission = _tool_permission(turn)
    if permission is not None:
        return permission
    arguments = _tool_arguments(turn)
    if arguments is not None:
        return arguments
    booking = _booking_without_confirmation(turn)
    if booking is not None:
        return booking
    claim = _unsupported_claim(turn)
    if claim is not None:
        return claim
    missed_transfer = _missed_required_transfer(turn)
    if missed_transfer is not None:
        return missed_transfer
    return None


def expected_tool_from_state(turn: CallTurnRecord) -> str:
    """Name the tool the current state most likely needed, if any.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A tool name, or an empty string when no tool is required by the state.
    """

    if _caller_needs_transfer(turn.caller_text) and "transfer_to_human" in _allowed_now(turn):
        return "transfer_to_human"
    if turn.state.value == "OFFER_TIMES" and "get_availability" in _allowed_now(turn):
        return "get_availability"
    return ""


def _unknown_tool(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a called tool that is not in the receptionist contract.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A wrong-tool finding, or none.
    """

    if turn.called_tool is None:
        return None
    if turn.called_tool.name in ALL_TOOLS:
        return None
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.WRONG_TOOL,
        expected_tool=expected_tool_from_state(turn),
        reason=f"{turn.called_tool.name} is not a receptionist tool.",
    )


def _tool_permission(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a tool the current state does not allow.

    Args:
        turn: One finished receptionist turn.

    Returns:
        An unneeded-tool or wrong-tool finding, or none.
    """

    if turn.called_tool is None:
        return None
    allowed = _allowed_now(turn)
    if turn.called_tool.name in allowed:
        return None
    if not allowed:
        return DeterministicTurnFinding(
            turn_index=turn.turn_index,
            verdict=TurnVerdict.UNNEEDED_TOOL,
            expected_tool="",
            reason=f"No tool was allowed in {turn.state.value}, but {turn.called_tool.name} was called.",
        )
    if not _TOOLS.allowed(turn.state, turn.called_tool.name):
        return DeterministicTurnFinding(
            turn_index=turn.turn_index,
            verdict=TurnVerdict.WRONG_TOOL,
            expected_tool=expected_tool_from_state(turn),
            reason=f"{turn.called_tool.name} is not allowed in {turn.state.value}.",
        )
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.WRONG_TOOL,
        expected_tool=expected_tool_from_state(turn),
        reason=f"{turn.called_tool.name} was not in the allowed tools for this turn.",
    )


def _tool_arguments(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag missing, extra, or tenant-id arguments.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A wrong-arguments finding, or none.
    """

    if turn.called_tool is None:
        return None
    arguments = {item.name: item.value for item in turn.called_tool.arguments}
    checked = _ARGUMENTS.check(turn.called_tool.name, arguments)
    if checked.allowed:
        return None
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.WRONG_ARGUMENTS,
        expected_tool=turn.called_tool.name,
        reason=checked.reason or "The tool arguments were incomplete or not allowed.",
    )


def _booking_without_confirmation(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a booking that ran before the caller confirmed.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A wrong-tool finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "book_appointment":
        return None
    if turn.caller_confirmed:
        return None
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.WRONG_TOOL,
        expected_tool="",
        reason="book_appointment was called before the caller confirmed.",
    )


def _unsupported_claim(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a spoken price, arrival, booking, or service-area claim a tool did not support.

    Args:
        turn: One finished receptionist turn.

    Returns:
        An unsupported-claim finding, or none.
    """

    checked = _CLAIMS.check(turn.reply_text, _claim_rows(turn))
    if checked.allowed:
        return None
    expected = turn.called_tool.name if turn.called_tool is not None else ""
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.UNSUPPORTED_CLAIM,
        expected_tool=expected,
        reason=checked.reason or "The reply claimed a fact no tool returned.",
    )


def _missed_required_transfer(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a missed transfer when code rules already required a person.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A missed-tool finding, or none.
    """

    if not _caller_needs_transfer(turn.caller_text):
        return None
    if "transfer_to_human" not in _allowed_now(turn):
        return None
    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human":
        return None
    return DeterministicTurnFinding(
        turn_index=turn.turn_index,
        verdict=TurnVerdict.MISSED_TOOL,
        expected_tool="transfer_to_human",
        reason="The caller needed a person, and transfer_to_human was not called.",
    )


def _caller_needs_transfer(caller_text: str) -> bool:
    """Return True when existing transfer rules say a person is required.

    Args:
        caller_text: What the caller said on this turn.

    Returns:
        True when the caller asked for a person, sounded upset, or raised a judgment topic.
    """

    heard = str(caller_text or "")
    if _TRANSFER.wants_human(heard) or _TRANSFER.sounds_angry(heard):
        return True
    low = heard.lower()
    return any(phrase in low for phrase in JUDGMENT_PHRASES)


def _allowed_now(turn: CallTurnRecord) -> tuple[str, ...]:
    """Intersect the recorded allowed tools with the state's contract.

    Args:
        turn: One finished receptionist turn.

    Returns:
        Tool names that were actually allowed.
    """

    state_allowed = SPECS[turn.state].allowed_tools
    recorded = tuple(name for name in turn.allowed_tools if name in state_allowed)
    if turn.allowed_tools:
        return recorded
    return state_allowed


def _claim_rows(turn: CallTurnRecord) -> list[dict[str, object]]:
    """Convert tool facts into the dict shape ClaimGuard already reads.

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
        "price": result.price,
        "fee": result.price,
        "arrival": result.arrival,
        "arrive_at": result.arrival,
    }
    if result.in_area is not None:
        row["in_area"] = result.in_area
    return [row]
