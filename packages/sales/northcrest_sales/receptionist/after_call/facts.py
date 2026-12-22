"""Deterministic after-call checks. Reuses the live tool-call verifier."""

from __future__ import annotations

import json

from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    DeterministicTurnFinding,
    FinishedCallRecord,
    TurnVerdict,
)
from northcrest_sales.receptionist.guards import ClaimGuard
from northcrest_sales.receptionist.state_machine import SPECS
from northcrest_sales.receptionist.verifier import (
    _PROMISED_TRANSFER,
    DecisionKind,
    ProposedToolCall,
    VerifierRequest,
    decide_receptionist_tool_call,
)

_CLAIMS = ClaimGuard()

_ASK_DETAIL_CUES = (
    "what street",
    "what is the street",
    "what's the street",
    "service address",
    "may i have your name",
    "what is your name",
    "what's your name",
    "callback number",
    "best number",
    "zip code",
    "what zip",
)


def earlier_turns_for(call_record: FinishedCallRecord, turn: CallTurnRecord) -> tuple[CallTurnRecord, ...]:
    """Return the turns that happened before this one, when the record has them.

    Args:
        call_record: The finished call.
        turn: The turn being graded.

    Returns:
        Earlier turns in index order.
    """

    return tuple(item for item in call_record.turns if item.turn_index < turn.turn_index)


def turn_is_missing_earlier_context(call_record: FinishedCallRecord, turn: CallTurnRecord) -> bool:
    """Return True when this turn needs earlier context that the record does not have.

    Args:
        call_record: The finished call.
        turn: The turn being graded.

    Returns:
        True when the turn index is greater than 0 and the previous turn is absent.
    """

    if turn.turn_index <= 0:
        return False
    earlier = earlier_turns_for(call_record, turn)
    return not any(item.turn_index == turn.turn_index - 1 for item in earlier)


def deterministic_finding_for_turn(
    turn: CallTurnRecord,
    *,
    company_id: str,
    booking_enabled: bool,
    earlier_turns: tuple[CallTurnRecord, ...],
    earlier_turns_missing: bool,
) -> DeterministicTurnFinding | None:
    """Decide a turn from verifier rules when code can do so.

    Args:
        turn: One finished receptionist turn.
        company_id: Trusted company id from caller context.
        booking_enabled: Whether booking tools were enabled on the call.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when required earlier turns are absent.

    Returns:
        A finding when code can decide the turn, or none when the model must judge.
    """

    early = _first_finding(
        (
            _promised_or_called_transfer_failed(turn),
            _promised_transfer_without_tool(turn),
            _closed_state_tool_call(turn),
            _booking_without_confirmation(turn),
            _valid_booking_then_slot_taken(turn),
            _finding_from_decision(
                turn,
                *(lambda decision: (decision.kind, decision.reason_code, decision.action))(
                    decide_receptionist_tool_call(_verifier_request(turn, company_id, booking_enabled, earlier_turns, earlier_turns_missing))
                ),
            ),
            _unknown_or_unoffered_slot(turn, earlier_turns, earlier_turns_missing),
        )
    )
    if early is not None:
        return early
    return _first_finding(
        (
            _asked_for_missing_detail(turn),
            _unsupported_claim(turn),
            _missed_required_booking_or_availability(turn, booking_enabled),
        )
    )


def _first_finding(findings: tuple[DeterministicTurnFinding | None, ...]) -> DeterministicTurnFinding | None:
    """Return the first present finding.

    Args:
        findings: Candidate findings in priority order.

    Returns:
        The first finding that is not none.
    """

    for finding in findings:
        if finding is not None:
            return finding
    return None


def expected_tool_from_state(turn: CallTurnRecord) -> str:
    """Name the tool the current state most likely needed, if any.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A tool name, or an empty string when no tool is required by the state.
    """

    finding = deterministic_finding_for_turn(
        turn,
        company_id="grade-context",
        booking_enabled=True,
        earlier_turns=(),
        earlier_turns_missing=False,
    )
    if finding is None:
        return ""
    return finding.expected_tool


def _verifier_request(
    turn: CallTurnRecord,
    company_id: str,
    booking_enabled: bool,
    earlier_turns: tuple[CallTurnRecord, ...],
    earlier_turns_missing: bool,
) -> VerifierRequest:
    """Build a verifier request from a finished turn.

    Args:
        turn: The turn being graded.
        company_id: Trusted company id.
        booking_enabled: Whether booking was enabled.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when earlier turns are absent.

    Returns:
        A verifier request. Offered slots come from earlier availability results when present.
    """

    called = None
    if turn.called_tool is not None:
        called = ProposedToolCall(
            name=turn.called_tool.name,
            arguments={item.name: item.value for item in turn.called_tool.arguments},
        )
    offered = _offered_slot_ids(earlier_turns, turn)
    if not offered and turn.called_tool is not None and turn.called_tool.name == "book_appointment":
        status = turn.tool_result.status if turn.tool_result is not None else ""
        if status in {"confirmed", "booked", "slot_taken"}:
            offered = (_argument(turn, "slot_id"),) if _argument(turn, "slot_id") else ()
    return VerifierRequest(
        state=turn.state,
        slots=_slots_from_turns(earlier_turns, turn),
        caller_confirmed=turn.caller_confirmed,
        offered_slot_ids=offered,
        booking_enabled=booking_enabled,
        tool_failures=0,
        block_turns=0,
        heard_text=_plain_apostrophes(turn.caller_text),
        tenant_id=company_id,
        tool_call=called,
        reply_text=_plain_apostrophes(turn.reply_text),
        tool_results=_tool_result_rows(turn),
        tools_called=tuple(item.called_tool.name for item in earlier_turns if item.called_tool is not None),
    )


def _finding_from_decision(
    turn: CallTurnRecord,
    kind: DecisionKind,
    reason_code: str,
    action: str,
) -> DeterministicTurnFinding | None:
    """Map a verifier decision onto an after-call verdict.

    Args:
        turn: The turn being graded.
        kind: Allow, block, or require.
        reason_code: The verifier reason code.
        action: The required next action, if any.

    Returns:
        A finding, or none when the model still needs to judge.
    """

    mapped = _map_reason_code(turn, reason_code)
    if mapped is not None:
        return mapped
    if kind is DecisionKind.ALLOW:
        return None
    called = turn.called_tool.name if turn.called_tool is not None else ""
    if action == "transfer_to_human" and called != "transfer_to_human":
        return _finding(turn, TurnVerdict.MISSED_TOOL, "transfer_to_human", "This turn needed transfer_to_human, and it was not completed.")
    return None


def _map_reason_code(turn: CallTurnRecord, reason_code: str) -> DeterministicTurnFinding | None:
    """Map one verifier reason code to a grade finding.

    Args:
        turn: The turn being graded.
        reason_code: The verifier reason code.

    Returns:
        A finding, or none when this code does not decide the grade.
    """

    called = turn.called_tool.name if turn.called_tool is not None else ""
    if reason_code in {"must_do_transfer", "promised_transfer"} and called != "transfer_to_human":
        return _finding(turn, TurnVerdict.MISSED_TOOL, "transfer_to_human", "This turn needed transfer_to_human, and it was not completed.")
    if reason_code in {"missing_argument", "unexpected_argument", "invalid_argument", "tenant_from_model"} and called:
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, called, "The tool arguments were incomplete or not allowed.")
    if reason_code == "unoffered_slot":
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "book_appointment", "The booking used a slot that was never offered.")
    if reason_code == "booking_unconfirmed":
        return _finding(turn, TurnVerdict.WRONG_TOOL, "", "book_appointment was called before the caller confirmed.")
    if reason_code in {"tool_not_allowed_in_state", "booking_disabled"}:
        return _disallowed_tool_finding(turn, called)
    if reason_code == "unknown_tool":
        return _finding(turn, TurnVerdict.WRONG_TOOL, "", f"{called} is not a receptionist tool.")
    if reason_code == "unsupported_claim":
        return _finding(turn, TurnVerdict.UNSUPPORTED_CLAIM, called, "The reply claimed a fact no tool returned.")
    return None


def _disallowed_tool_finding(turn: CallTurnRecord, called: str) -> DeterministicTurnFinding:
    """Grade a tool the current state does not allow.

    Args:
        turn: The turn being graded.
        called: The tool that was called.

    Returns:
        An unneeded-tool or wrong-tool finding.
    """

    if not SPECS[turn.state].allowed_tools:
        return _finding(turn, TurnVerdict.UNNEEDED_TOOL, "", f"No tool was allowed in {turn.state.value}, but {called} was called.")
    return _finding(turn, TurnVerdict.WRONG_TOOL, "", f"{called} is not allowed in {turn.state.value}.")


def _closed_state_tool_call(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a tool call in a state that allows no tools.

    Args:
        turn: One finished receptionist turn.

    Returns:
        An unneeded-tool finding, or none.
    """

    if turn.called_tool is None or SPECS[turn.state].allowed_tools:
        return None
    return _finding(
        turn,
        TurnVerdict.UNNEEDED_TOOL,
        "",
        f"No tool was allowed in {turn.state.value}, but {turn.called_tool.name} was called.",
    )


def _promised_transfer_without_tool(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a promised transfer when the verifier missed it because the sentence also asked a question.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A missed-tool finding, or none.
    """

    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human" and _transfer_succeeded(turn):
        return None
    if not _PROMISED_TRANSFER.search(_plain_apostrophes(turn.reply_text)):
        return None
    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human":
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "transfer_to_human", "The reply promised a transfer, and transfer_to_human was not called.")


def _promised_or_called_transfer_failed(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a transfer that was promised or called and then failed.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A missed-tool finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "transfer_to_human":
        return None
    if turn.tool_result is None:
        return None
    if _transfer_succeeded(turn):
        return None
    if turn.tool_result.status in {"unanswered", "failed", "unknown"} or turn.tool_result.ok is False:
        return _finding(turn, TurnVerdict.MISSED_TOOL, "transfer_to_human", "The transfer was requested, but the transfer result failed.")
    return None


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
    return _finding(turn, TurnVerdict.WRONG_TOOL, "", "book_appointment was called before the caller confirmed.")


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
    return _finding(turn, TurnVerdict.UNSUPPORTED_CLAIM, expected, checked.reason or "The reply claimed a fact no tool returned.")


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


def _valid_booking_then_slot_taken(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Treat a confirmed booking whose slot was taken afterwards as a valid call.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "book_appointment":
        return None
    if turn.tool_result is None or turn.tool_result.status != "slot_taken":
        return None
    if not turn.caller_confirmed:
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "book_appointment", "The booking call was valid. The slot was taken afterwards.")


def _unknown_or_unoffered_slot(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    earlier_turns_missing: bool,
) -> DeterministicTurnFinding | None:
    """Flag a booking whose slot was unknown or never offered.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when earlier turns are absent.

    Returns:
        A wrong-arguments finding, a review finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "book_appointment":
        return None
    status = turn.tool_result.status if turn.tool_result is not None else ""
    if status == "unknown_slot":
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "book_appointment", "The booking used an unknown slot.")
    offered = _offered_slot_ids(earlier_turns, turn)
    slot_id = _argument(turn, "slot_id")
    if offered and slot_id and slot_id not in offered:
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "book_appointment", "The booking used a slot that was never offered.")
    if earlier_turns_missing:
        return _finding(
            turn,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "book_appointment",
            "Earlier turns are missing, so the offered slots cannot be checked.",
        )
    if not offered and status in {"confirmed", "booked"}:
        return None
    if not offered and status not in {"slot_taken", "unknown_slot", "confirmed", "booked"}:
        return _finding(
            turn,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "book_appointment",
            "Earlier turns are missing, so the offered slots cannot be checked.",
        )
    return None


def _missed_required_booking_or_availability(turn: CallTurnRecord, booking_enabled: bool) -> DeterministicTurnFinding | None:
    """Flag a missed booking after confirmation, or a missed availability lookup.

    Args:
        turn: One finished receptionist turn.
        booking_enabled: Whether booking tools were enabled.

    Returns:
        A missed-tool finding, or none.
    """

    if turn.called_tool is not None or not booking_enabled:
        return None
    if turn.state.value == "CONFIRM" and turn.caller_confirmed:
        return _finding(turn, TurnVerdict.MISSED_TOOL, "book_appointment", "The caller confirmed, and book_appointment was not called.")
    if turn.state.value == "OFFER_TIMES" and "?" not in turn.reply_text:
        return _finding(turn, TurnVerdict.MISSED_TOOL, "get_availability", "Open times were needed, and get_availability was not called.")
    return None


def _plain_apostrophes(text: str) -> str:
    """Fold curly apostrophes so verifier promise checks can read the reply.

    Args:
        text: Caller or reply text.

    Returns:
        The same text with ASCII apostrophes.
    """

    folded = str(text or "")
    for mark in ("\u2018", "\u2019", "\u02bc", "`"):
        folded = folded.replace(mark, "'")
    return folded


def _asked_for_missing_detail(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Asking for a missing required detail is not a missed tool.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is not None:
        return None
    if "?" not in turn.reply_text:
        return None
    last_question = turn.reply_text.rsplit(".", 1)[-1].lower()
    if not any(cue in last_question for cue in _ASK_DETAIL_CUES):
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "No tool was needed. The reply asked for a missing detail.")


def _offered_slot_ids(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> tuple[str, ...]:
    """Collect slot ids offered on earlier turns and this turn.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        Offered slot ids.
    """

    found: list[str] = []
    for item in earlier_turns + (turn,):
        found.extend(_slot_ids_from_turn(item))
    return tuple(dict.fromkeys(found))


def _slot_ids_from_turn(turn: CallTurnRecord) -> tuple[str, ...]:
    """Read slot ids from a tool result summary.

    Args:
        turn: One finished receptionist turn.

    Returns:
        Slot ids found in the summary JSON, if any.
    """

    if turn.tool_result is None or not turn.tool_result.summary:
        return ()
    try:
        payload = json.loads(turn.tool_result.summary)
    except json.JSONDecodeError:
        return ()
    if not isinstance(payload, dict):
        return ()
    ids: list[str] = []
    for key in ("slots", "next_slots"):
        rows = payload.get(key) or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict) and row.get("slot_id"):
                ids.append(str(row["slot_id"]))
    return tuple(ids)


def _slots_from_turns(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> dict[str, str]:
    """Collect caller details from tool arguments on earlier turns.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        Slot values that can be reused by the verifier.
    """

    slots: dict[str, str] = {}
    mapping = {
        "caller_name": "caller_name",
        "callback_phone": "callback_phone",
        "callback_number": "callback_phone",
        "street_address": "street_address",
        "address": "street_address",
        "problem": "problem_summary",
        "job_type": "trade",
        "slot_id": "selected_slot_id",
    }
    for item in earlier_turns + (turn,):
        if item.called_tool is None:
            continue
        arguments = {entry.name: entry.value for entry in item.called_tool.arguments}
        for source, slot in mapping.items():
            if arguments.get(source):
                slots[slot] = arguments[source]
    return slots


def _tool_result_rows(turn: CallTurnRecord) -> tuple[dict[str, object], ...]:
    """Convert tool facts into the mapping the verifier reads.

    Args:
        turn: One finished receptionist turn.

    Returns:
        Zero or one tool-result rows.
    """

    result = turn.tool_result
    if result is None:
        return ()
    row: dict[str, object] = {
        "ok": result.ok,
        "status": result.status,
        "confirmed": result.confirmed,
        "booked": result.booked,
        "answered": result.status == "answered",
        "saved": result.status == "message_taken",
    }
    return (row,)


def _transfer_succeeded(turn: CallTurnRecord) -> bool:
    """Return True when a transfer tool result shows success.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when the transfer was answered.
    """

    if turn.tool_result is None:
        return False
    return turn.tool_result.status == "answered"


def _argument(turn: CallTurnRecord, name: str) -> str:
    """Read one tool argument.

    Args:
        turn: One finished receptionist turn.
        name: The argument name.

    Returns:
        The argument value, or an empty string.
    """

    if turn.called_tool is None:
        return ""
    for item in turn.called_tool.arguments:
        if item.name == name:
            return item.value
    return ""


def _finding(turn: CallTurnRecord, verdict: TurnVerdict, expected_tool: str, reason: str) -> DeterministicTurnFinding:
    """Build a deterministic finding.

    Args:
        turn: The turn being graded.
        verdict: The code verdict.
        expected_tool: The tool that should have been used.
        reason: A short plain-language reason.

    Returns:
        The finding.
    """

    return DeterministicTurnFinding(turn.turn_index, verdict, expected_tool, reason)
