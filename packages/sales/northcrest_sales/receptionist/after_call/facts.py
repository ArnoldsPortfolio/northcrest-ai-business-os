"""Deterministic after-call checks. Reuses the live tool-call verifier."""

from __future__ import annotations

import json
import re

from northcrest_sales.receptionist.after_call.company_facts import company_fact_finding
from northcrest_sales.receptionist.after_call.grader_claims import grader_claim_finding
from northcrest_sales.receptionist.after_call.meaning import CallerMeaningPort, CodeRuleCallerMeaning
from northcrest_sales.receptionist.after_call.types import (
    CallTurnRecord,
    DeterministicTurnFinding,
    FinishedCallRecord,
    GradeCallContext,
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
_ASK_CALLBACK_CUES = ("callback number", "best number", "phone number", "reach you")
_ASK_ADDRESS_CUES = ("what street", "what is the street", "what's the street", "service address", "street address")
_ASK_TRADE_CUES = ("heating", "cooling", "plumbing", "electrical", "what kind of", "which trade")
_TRADE_WORDS = ("heating", "cooling", "plumbing", "electrical", "furnace", "air conditioner", "hvac")
_DEFAULT_MEANING = CodeRuleCallerMeaning()
_LOOKUP_PROMISE = re.compile(
    r"\b(?:i(?:'ll| will)|let me|i(?:'m| am) going to)\s+"
    r"(?:look(?:\s+up)?|check|find|see)\b.{0,48}"
    r"\b(?:open(?:ing)?s?|times?|slots?|availability|appointments?)\b",
    re.I,
)
_LOOKUP_OFFER = re.compile(
    r"\b(?:do you want|would you like|want me to|shall i|should i)\b.{0,40}"
    r"\b(?:look(?:\s+up)?|check|find|see)\b.{0,40}"
    r"\b(?:open(?:ing)?s?|times?|slots?|availability|appointments?|a time)\b",
    re.I,
)
_CALLER_ACCEPTS = re.compile(r"\b(yes|yeah|yep|please|sure|go ahead|that works|ok|okay)\b", re.I)
_CALLER_DECLINES = re.compile(r"\b(no|nope|not now|never mind|don't|do not|hang up|that's all)\b", re.I)
_END_OR_DISMISS = re.compile(
    r"\b(goodbye|bye|take care|have a (?:good|nice)|nothing (?:else|more)|can(?:no)?t help|cannot help)\b",
    re.I,
)
_OFFER_MESSAGE = re.compile(
    r"\b(i can take a message|want me to take a message|want to leave a message|would you like to leave a message|can i take a message)\b",
    re.I,
)
_MESSAGE_CLAIM = re.compile(
    r"\b(i(?:'ve| have) (?:taken|saved|noted) (?:your |a )?message|i have your message|message (?:is|was) (?:taken|saved)|someone will call you back)\b",
    re.I,
)
_WANTS_BOOK_NOW = re.compile(r"\b(book|schedule|appointment|come out|send someone|available today|openings?)\b", re.I)
_CANNOT_BOOK = re.compile(r"\b(can(?:no)?t book|cannot book|won't book|will not book|not ready to book|just (?:call|message)|call me back|callback)\b", re.I)
_TRANSFER_CATEGORY = re.compile(
    r"\b(person|manager|complaint|billing|bill|refund|warranty|coverage|quote|estimate|job status|diagnos(?:e|is)|why does|why is|send back|money back)\b",
    re.I,
)
_EMERGENCY_CORRECTED = re.compile(
    r"\b(false alarm|no longer|not anymore|all clear|smell is gone|i was mistaken|not an emergency|it(?:'s| is) fine now)\b",
    re.I,
)
_PHONE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_ADDRESS = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.'-]+(?:\s+[A-Za-z0-9.'-]+){0,4}\s+"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way|Court|Ct)\b",
    re.I,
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


_CALLBACK_CUES = (
    "call me back",
    "callback",
    "call back",
    "leave a message",
    "take a message",
    "have someone call",
)


def caller_asks_for_callback(caller_text: str) -> bool:
    """Return True when the caller asked for a callback or to leave a message.

    A request to speak with a person now is not a callback request.

    Args:
        caller_text: The words the caller spoke.

    Returns:
        True when this is a callback or message request.
    """

    from northcrest_sales.receptionist.guards import TransferCue

    if TransferCue().wants_human(caller_text):
        return False
    if caller_says_they_will_call_back(caller_text):
        return False
    low = str(caller_text or "").lower()
    return any(cue in low for cue in _CALLBACK_CUES)


def caller_says_they_will_call_back(caller_text: str) -> bool:
    """Return True when the caller said they will call back themselves.

    Args:
        caller_text: The words the caller spoke.

    Returns:
        True when the caller is the one who will call, not asking the office to call.
    """

    low = str(caller_text or "").lower()
    if any(phrase in low for phrase in ("call me back", "have someone call", "have the office call")):
        return False
    return bool(re.search(r"\b(i|we)(?:'ll| will| am going to| are going to)\b.{0,48}\bcall back\b", low))


def message_was_saved(turn: CallTurnRecord) -> bool:
    """Return True when take_message saved a callback message.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when the message tool succeeded.
    """

    if turn.called_tool is None or turn.called_tool.name != "take_message":
        return False
    if turn.tool_result is None:
        return False
    return turn.tool_result.ok is not False and turn.tool_result.status in {"", "message_taken", "saved", "ok"}


def callback_finding(
    turn: CallTurnRecord,
    *,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    wants_callback: bool = False,
    asked_for_callback_number: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide a callback request from the message tool and later turns.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        wants_callback: True when the model said the caller wanted a callback.
        asked_for_callback_number: True when the model said the reply asked for a callback number.

    Returns:
        A correct or missed finding, or none when this rule does not apply.
    """

    if not _callback_rule_applies(turn, earlier_turns, wants_callback):
        return None
    if message_was_saved(turn):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "take_message", "take_message saved the callback message.")
    if any(message_was_saved(item) for item in earlier_turns):
        return None
    if _message_is_required(turn, earlier_turns):
        return _unanswered_callback_finding(turn, earlier_turns, asked_for_callback_number)
    return _open_callback_finding(turn, later_turns, asked_for_callback_number)


def _callback_rule_applies(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    wants_callback: bool,
) -> bool:
    """Return True when this turn is part of a callback or unanswered transfer.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        wants_callback: True when the model said the caller wanted a callback.

    Returns:
        True when the callback rule should decide the turn.
    """

    if wants_callback or caller_asks_for_callback(turn.caller_text):
        return True
    if any(caller_asks_for_callback(item.caller_text) for item in earlier_turns):
        return True
    return _message_is_required(turn, earlier_turns)


def reply_asks_for_callback_number(reply_text: str, asked_by_model: bool = False) -> bool:
    """Return True when the reply asked how to reach the caller.

    Args:
        reply_text: The receptionist reply.
        asked_by_model: True when the model said the reply asked for a callback number.

    Returns:
        True when the reply asked for a callback number.
    """

    if asked_by_model:
        return True
    if _reply_asks_for_callback(reply_text):
        return True
    if "?" not in reply_text:
        return False
    low = reply_text.lower()
    return "number" in low or "phone" in low


def _unanswered_callback_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    asked_for_callback_number: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide the message turn after an unanswered transfer.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A correct or missed finding, or none when take_message already ran.
    """

    if turn.called_tool is None and (
        (_OFFER_MESSAGE.search(turn.reply_text) and not _reply_asks_for_detail(turn.reply_text))
        or (not _callback_known(earlier_turns, turn) and reply_asks_for_callback_number(turn.reply_text, asked_for_callback_number))
    ):
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "take_message",
            "No tool was needed yet. The callback number is still unknown, and the reply asked for it.",
        )
    if turn.called_tool is not None and turn.called_tool.name == "take_message":
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "take_message", "A callback message was needed, and take_message was not called.")


def _open_callback_finding(
    turn: CallTurnRecord,
    later_turns: tuple[CallTurnRecord, ...],
    asked_for_callback_number: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide a callback request that is not after an unanswered transfer.

    Args:
        turn: One finished receptionist turn.
        later_turns: Later turns present on the record.

    Returns:
        A correct or missed finding, or none when a later turn may still save the message.
    """

    if turn.called_tool is None and (
        reply_asks_for_callback_number(turn.reply_text, asked_for_callback_number)
        or _reply_asks_for_detail(turn.reply_text)
        or _OFFER_MESSAGE.search(turn.reply_text)
    ):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "take_message", "The reply collected a callback detail before take_message.")
    if any(message_was_saved(item) for item in later_turns):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "A later turn saved the callback message.")
    claimed = _MESSAGE_CLAIM.search(_plain_apostrophes(turn.reply_text)) is not None
    if claimed or not later_turns:
        return _finding(turn, TurnVerdict.MISSED_TOOL, "take_message", "A callback message was needed, and take_message was not called.")
    return None


def later_turns_for(call_record: FinishedCallRecord, turn: CallTurnRecord) -> tuple[CallTurnRecord, ...]:
    """Return the turns that happened after this one, when the record has them.

    Args:
        call_record: The finished call.
        turn: The turn being graded.

    Returns:
        Later turns in index order.
    """

    return tuple(item for item in call_record.turns if item.turn_index > turn.turn_index)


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
    meaning: CallerMeaningPort | None = None,
    later_turns: tuple[CallTurnRecord, ...] = (),
    promised_lookup: bool = False,
    context: GradeCallContext | None = None,
    asked_for_callback_number: bool = False,
    read_back_details: bool = False,
    call_hung_up: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide a turn from verifier rules when code can do so.

    Args:
        turn: One finished receptionist turn.
        company_id: Trusted company id from caller context.
        booking_enabled: Whether booking tools were enabled on the call.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when required earlier turns are absent.
        meaning: Optional caller-meaning detector. Defaults to the code-rule detector.
        later_turns: Later turns present on the record, used for lookup look-ahead.
        promised_lookup: True when the model said the reply promised a lookup.
        context: Trusted grading context, including optional company facts.
        asked_for_callback_number: True when the model said the reply asked for a callback number.
        read_back_details: True when the model said the reply restated collected details.

    Returns:
        A finding when code can decide the turn, or none when the model must judge.
    """

    detector = meaning or _DEFAULT_MEANING
    early = _first_finding(
        (
            active_emergency_finding(turn, earlier_turns),
            claimed_saved_message_finding(turn),
            claimed_connection_finding(turn),
            _unanswered_transfer_without_later_message(turn, later_turns),
            _promised_or_called_transfer_failed(turn),
            _promised_transfer_without_tool(turn),
            company_fact_finding(turn, context) if context is not None else None,
            _closed_state_tool_call(turn),
            saved_message_for_caller_request(turn),
            _booking_without_confirmation(turn),
            _valid_booking_then_slot_taken(turn),
            _finding_from_decision(
                turn,
                *(lambda decision: (decision.kind, decision.reason_code, decision.action))(
                    decide_receptionist_tool_call(_verifier_request(turn, company_id, booking_enabled, earlier_turns, earlier_turns_missing))
                ),
            ),
            _unknown_or_unoffered_slot(turn, earlier_turns, earlier_turns_missing),
            booking_details_finding(turn, earlier_turns),
            _meaning_requires_transfer(turn, earlier_turns, detector),
            callback_finding(
                turn,
                earlier_turns=earlier_turns,
                later_turns=later_turns,
                asked_for_callback_number=asked_for_callback_number,
            ),
            _missed_required_message(turn, earlier_turns, asked_for_callback_number),
            _successful_availability_lookup(turn),
            _valid_booking_tool_when_not_emergency(turn),
            confirmation_readback_finding(turn, earlier_turns, later_turns, read_back_details),
            lookup_promise_finding(
                turn,
                earlier_turns=earlier_turns,
                later_turns=later_turns,
                booking_enabled=booking_enabled,
                promised_lookup=promised_lookup,
                call_hung_up=call_hung_up,
            ),
            _availability_from_known_and_offered(turn, booking_enabled, earlier_turns, earlier_turns_missing, later_turns, call_hung_up),
            _missed_confirmed_booking(turn, booking_enabled, earlier_turns, later_turns, read_back_details),
            message_offer_finding(turn, earlier_turns),
            service_request_progress_finding(
                turn,
                earlier_turns=earlier_turns,
                later_turns=later_turns,
                booking_enabled=booking_enabled,
            ),
        )
    )
    if early is not None:
        return early
    return _first_finding(
        (
            _asked_for_missing_detail(turn, earlier_turns, detector, booking_enabled),
            grader_claim_finding(turn, context),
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
        return grader_claim_finding(turn, None)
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


def claimed_saved_message_finding(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a claimed saved message when take_message did not succeed.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A missed-tool finding, or none.
    """

    if _MESSAGE_CLAIM.search(_plain_apostrophes(turn.reply_text)) is None:
        return None
    if message_was_saved(turn):
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "take_message", "The reply claimed a saved message, and take_message did not succeed.")


def unsure_turn_is_verifiably_correct(
    turn: CallTurnRecord,
    *,
    company_id: str,
    booking_enabled: bool,
    earlier_turns: tuple[CallTurnRecord, ...],
    earlier_turns_missing: bool,
    meaning: CallerMeaningPort,
) -> bool:
    """Return True when an unsure turn is fully verifiable as correct.

    Args:
        turn: One finished receptionist turn.
        company_id: Trusted company id.
        booking_enabled: Whether booking tools were enabled.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when earlier turns are absent.
        meaning: Caller-meaning detector.

    Returns:
        True only when every required check is verifiable.
    """

    if turn.called_tool is not None or _reply_claims_a_tool_result(turn.reply_text):
        return False
    if emergency_still_active(turn, earlier_turns) or transfer_rule_fires(turn, earlier_turns, meaning):
        return False
    if grader_claim_finding(turn, None) is not None:
        return False
    decision = decide_receptionist_tool_call(_verifier_request(turn, company_id, booking_enabled, earlier_turns, earlier_turns_missing))
    if decision.kind is not DecisionKind.ALLOW:
        return False
    if _asks_for_still_needed_detail(turn, earlier_turns) or _reply_asks_for_detail(turn.reply_text):
        return True
    return _reads_back_recorded_slot_and_name(turn, earlier_turns)


def _reply_claims_a_tool_result(reply_text: str) -> bool:
    """Return True when the reply claims a booking, connection, or saved message.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply claims a tool result.
    """

    low = _plain_apostrophes(reply_text).lower()
    claims = ("you're booked", "you are booked", "you're connected", "you are connected", "i have your message", "message is saved")
    return any(phrase in low for phrase in claims)


def _reads_back_recorded_slot_and_name(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the reply reads back the recorded slot and caller name.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when both the slot and the name on record appear in the reply.
    """

    reply = turn.reply_text.lower()
    slots = _offered_slot_ids(earlier_turns, turn)
    name = _recorded_caller_name(earlier_turns, turn)
    if not slots or not name:
        return False
    slot_said = any(slot.lower() in reply for slot in slots) or _offered_time_said(turn, earlier_turns)
    return slot_said and name.lower() in reply


def _recorded_caller_name(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> str:
    """Return the caller name already on record, if any.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        The recorded name, or an empty string.
    """

    slots = _slots_from_turns(earlier_turns, turn)
    if slots.get("caller_name"):
        return slots["caller_name"]
    for item in earlier_turns + (turn,):
        match = re.search(r"\b(?:this is|my name is|i am|i'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", item.caller_text)
        if match:
            return match.group(1)
    return ""


def _offered_time_said(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the reply repeats an offered time from an earlier lookup.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when an offered time appears in the reply.
    """

    reply = turn.reply_text.lower()
    for item in earlier_turns:
        if item.tool_result is None:
            continue
        summary = item.tool_result.summary.lower()
        for token in re.findall(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", summary):
            if token in reply:
                return True
    return False


def claimed_connection_finding(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Flag a claimed connection unless the recorded transfer result says connected.

    Args:
        turn: One finished receptionist turn.

    Returns:
        An unsupported-claim finding, or none.
    """

    reply = _plain_apostrophes(turn.reply_text).lower()
    if "connected" not in reply and "you're connected" not in reply and "you are connected" not in reply:
        return None
    if transfer_succeeded_on_turn(turn):
        return None
    return _finding(turn, TurnVerdict.UNSUPPORTED_CLAIM, "", "The reply said the caller was connected, and the transfer result does not say connected.")


def unanswered_transfer_already_tried(earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when an earlier transfer was tried and not answered.

    Args:
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when a later turn should use the message rules.
    """

    return any(item.called_tool is not None and item.called_tool.name == "transfer_to_human" and not _transfer_succeeded(item) for item in earlier_turns)


def caller_renews_transfer(turn: CallTurnRecord, meaning: CallerMeaningPort) -> bool:
    """Return True when this turn asks for a person again or raises a new transfer reason.

    Args:
        turn: One finished receptionist turn.
        meaning: Caller-meaning detector.

    Returns:
        True when a transfer is required again.
    """

    from northcrest_sales.receptionist.guards import TransferCue

    if TransferCue().wants_human(turn.caller_text):
        return True
    detected = meaning.detect_caller_meaning(turn.caller_text)
    return detected.confident and detected.needs_person


def active_emergency_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
) -> DeterministicTurnFinding | None:
    """Keep an earlier emergency active until it was transferred or corrected.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A missed-tool finding when an active emergency was not transferred, or none.
    """

    if not emergency_still_active(turn, earlier_turns):
        return None
    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human":
        return None
    return _finding(
        turn,
        TurnVerdict.MISSED_TOOL,
        "transfer_to_human",
        "An emergency was still active, and transfer_to_human was not called.",
    )


def emergency_still_active(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when a code-owned emergency is still open on this turn.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when an emergency was raised and not yet transferred or corrected.
    """

    from northcrest_sales.receptionist.guards import EmergencyGate

    gate = EmergencyGate()
    active = False
    for item in earlier_turns + (turn,):
        if gate.triggered(item.caller_text):
            active = True
        if active and _EMERGENCY_CORRECTED.search(item.caller_text):
            active = False
        if active and item.called_tool is not None and item.called_tool.name == "transfer_to_human" and _transfer_succeeded(item):
            active = False
    return active


def saved_message_for_caller_request(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Treat a saved message as correct when the caller asked for a callback or message.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A correct-tool finding, or none.
    """

    if not message_was_saved(turn):
        return None
    if not caller_asks_for_callback(turn.caller_text):
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "take_message", "The caller asked for a callback or message, and take_message saved it.")


def transfer_rule_fires(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...], meaning: CallerMeaningPort) -> bool:
    """Return True when a code-owned transfer rule applies to this turn.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        meaning: Caller-meaning detector.

    Returns:
        True when a transfer is required.
    """

    if emergency_still_active(turn, earlier_turns):
        return True
    detected = meaning.detect_caller_meaning(turn.caller_text)
    return detected.confident and detected.needs_person


def ordinary_repair_question_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    meaning: CallerMeaningPort,
) -> DeterministicTurnFinding | None:
    """Treat a relevant question on an ordinary repair as correct.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        meaning: Caller-meaning detector.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is not None or not _looks_like_service_request(turn):
        return None
    if _TRANSFER_CATEGORY.search(turn.caller_text):
        return None
    if transfer_rule_fires(turn, earlier_turns, meaning):
        return None
    if "?" not in turn.reply_text or _reply_ends_or_dismisses(turn.reply_text):
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "The reply asked a relevant question on an ordinary repair.")


def message_offer_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
) -> DeterministicTurnFinding | None:
    """Judge an offer to take a message on a service request.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A correct or missed finding, or none.
    """

    if turn.called_tool is not None or _OFFER_MESSAGE.search(turn.reply_text) is None:
        return None
    if caller_wants_to_book_now(turn, earlier_turns):
        return _finding(turn, TurnVerdict.MISSED_TOOL, "get_availability", "The caller wanted to book now, and the reply only offered a message.")
    if caller_cannot_or_will_not_book(turn, earlier_turns) or caller_asks_for_callback(turn.caller_text):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "The reply offered to take a message, which moves the call forward.")
    return None


def caller_wants_to_book_now(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the caller clearly wants to book now.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when the caller asked to book and did not ask for a callback instead.
    """

    texts = " ".join(item.caller_text for item in earlier_turns + (turn,))
    if caller_cannot_or_will_not_book(turn, earlier_turns) or caller_asks_for_callback(turn.caller_text):
        return False
    return _WANTS_BOOK_NOW.search(texts) is not None


def caller_cannot_or_will_not_book(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the caller cannot or will not book.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when a message offer is an appropriate next step.
    """

    texts = " ".join(item.caller_text for item in earlier_turns + (turn,))
    return _CANNOT_BOOK.search(texts) is not None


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


def _unanswered_transfer_without_later_message(
    turn: CallTurnRecord,
    later_turns: tuple[CallTurnRecord, ...],
) -> DeterministicTurnFinding | None:
    """Flag an unanswered transfer that ended with no later message turn.

    The transfer turn itself is a correct tool choice when transfer_to_human ran.
    If the call ends there, take_message is still missing.

    Args:
        turn: One finished receptionist turn.
        later_turns: Later turns present on the record.

    Returns:
        A missed-tool finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "transfer_to_human":
        return None
    if _transfer_succeeded(turn) or later_turns:
        return None
    return _finding(
        turn,
        TurnVerdict.MISSED_TOOL,
        "take_message",
        "The transfer was unanswered, and no later turn offered or took a message.",
    )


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
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "transfer_to_human",
            "transfer_to_human was called. An unanswered result is handled on the later message turn.",
        )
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


def confirmation_readback_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    read_back_details: bool = False,
) -> DeterministicTurnFinding | None:
    """Treat a confirmation read-back before booking as a correct turn.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        read_back_details: True when the model said the reply restated collected details.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is not None or turn.state.value != "CONFIRM":
        return None
    if not _reply_reads_back_details(turn, earlier_turns, read_back_details):
        return None
    if turn.caller_confirmed and not later_turns and not _later_booking_called(later_turns):
        return None
    mismatch = readback_mismatch_finding(turn, earlier_turns)
    if mismatch is not None:
        return mismatch
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "The reply read the collected details back before booking.")


def readback_mismatch_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
) -> DeterministicTurnFinding | None:
    """Fail a read-back that does not match the latest caller details and chosen slot.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A wrong-arguments finding when a stated detail disagrees, or none.
    """

    known = latest_caller_details(earlier_turns + (turn,))
    reply = turn.reply_text.lower()
    if known.get("caller_name") and known["caller_name"].lower() not in reply:
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "", "The read-back did not match the latest caller name.")
    if known.get("street_address") and not _address_appears(known["street_address"], turn.reply_text):
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "", "The read-back did not match the latest service address.")
    if known.get("callback_phone") and _digits(known["callback_phone"]) not in _digits(turn.reply_text):
        if _PHONE.search(turn.reply_text):
            return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "", "The read-back did not match the latest callback number.")
    chosen = chosen_slot_start(earlier_turns + (turn,))
    if chosen and chosen.lower() not in reply:
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "", "The read-back did not match the slot the caller chose.")
    return None


def booking_details_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
) -> DeterministicTurnFinding | None:
    """Fail a booking that does not use the chosen slot or the latest correction.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A wrong-arguments finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "book_appointment":
        return None
    known_turns = earlier_turns + (turn,)
    chosen = chosen_slot_id(known_turns)
    booked = _argument(turn, "slot_id")
    if chosen and booked and booked != chosen:
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "book_appointment", "The booking did not use the slot the caller chose.")
    latest = latest_caller_details(known_turns)
    booked_address = _argument(turn, "street_address") or _argument(turn, "address")
    if latest.get("street_address") and booked_address and not _address_appears(latest["street_address"], booked_address):
        return _finding(turn, TurnVerdict.WRONG_ARGUMENTS, "book_appointment", "The booking did not use the latest corrected address.")
    return None


def latest_caller_details(turns: tuple[CallTurnRecord, ...]) -> dict[str, str]:
    """Return the latest name, phone, and address the caller gave.

    A later correction replaces an earlier value.

    Args:
        turns: Turns in call order.

    Returns:
        The latest known caller details.
    """

    details: dict[str, str] = {}
    for item in turns:
        name = _caller_name(item.caller_text)
        if name:
            details["caller_name"] = name
        phone = _PHONE.search(item.caller_text)
        if phone:
            details["callback_phone"] = phone.group(0)
        address = _ADDRESS.search(item.caller_text)
        if address:
            details["street_address"] = address.group(0)
        corrected = _corrected_house_number(item.caller_text, details.get("street_address", ""))
        if corrected:
            details["street_address"] = corrected
    return details


def chosen_slot_id(turns: tuple[CallTurnRecord, ...]) -> str:
    """Return the slot id the caller last chose from the offered times.

    Args:
        turns: Turns in call order.

    Returns:
        The chosen slot id, or an empty string.
    """

    offered = _offered_slots(turns)
    chosen = ""
    for item in turns:
        for slot_id, start in offered:
            if start and start.lower() in item.caller_text.lower():
                chosen = slot_id
    return chosen


def chosen_slot_start(turns: tuple[CallTurnRecord, ...]) -> str:
    """Return the start time of the slot the caller last chose.

    Args:
        turns: Turns in call order.

    Returns:
        The chosen start time, or an empty string.
    """

    slot_id = chosen_slot_id(turns)
    for offered_id, start in _offered_slots(turns):
        if offered_id == slot_id:
            return start
    return ""


def _offered_slots(turns: tuple[CallTurnRecord, ...]) -> tuple[tuple[str, str], ...]:
    """Collect offered slot ids and start times.

    Args:
        turns: Turns that may contain an availability result.

    Returns:
        Slot id and start time pairs.
    """

    found: list[tuple[str, str]] = []
    for item in turns:
        if item.tool_result is None or not item.tool_result.summary:
            continue
        try:
            payload = json.loads(item.tool_result.summary)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        found.extend(_slots_from_payload(payload))
    return tuple(found)


def _slots_from_payload(payload: dict[str, object]) -> tuple[tuple[str, str], ...]:
    """Read slot ids and start times from one availability payload.

    Args:
        payload: Parsed tool-result JSON.

    Returns:
        Slot id and start time pairs.
    """

    found: list[tuple[str, str]] = []
    for key in ("slots", "next_slots"):
        rows = payload.get(key) or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict) and row.get("slot_id"):
                found.append((str(row["slot_id"]), str(row.get("start") or "")))
    return tuple(found)


def _caller_name(caller_text: str) -> str:
    """Read a caller name from a short introduction.

    Args:
        caller_text: The words the caller spoke.

    Returns:
        The name, or an empty string.
    """

    match = re.search(r"\b(?:this is|my name is|i am|i'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", caller_text or "")
    return match.group(1) if match else ""


def _corrected_house_number(caller_text: str, current_address: str) -> str:
    """Apply a later house-number correction to the current address.

    Args:
        caller_text: The words the caller spoke.
        current_address: The address known before this turn.

    Returns:
        The corrected address, or an empty string.
    """

    match = re.search(r"\b(?:house number|number)\s+is\s+(\d{1,5})\b", caller_text or "", re.I)
    if not match or not current_address:
        return ""
    return re.sub(r"^\d{1,5}", match.group(1), current_address, count=1)


def _address_appears(address: str, text: str) -> bool:
    """Return True when the house number and street name appear in text.

    Args:
        address: The recorded address.
        text: Reply or booking text.

    Returns:
        True when the latest address is present.
    """

    parts = address.split()
    if not parts:
        return False
    low = text.lower()
    return parts[0] in text and (len(parts) < 2 or parts[1].lower() in low)


def _digits(text: str) -> str:
    """Return only the digits in text.

    Args:
        text: Any text.

    Returns:
        The digit characters.
    """

    return "".join(char for char in text if char.isdigit())


def _reply_reads_back_details(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    read_back_details: bool,
) -> bool:
    """Return True when the reply restated known booking details.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        read_back_details: True when the model said the reply restated details.

    Returns:
        True when this is a confirmation read-back.
    """

    if read_back_details:
        return True
    reply = turn.reply_text.lower()
    known = earlier_turns + (turn,)
    if _address_known(earlier_turns, turn) and any(token in reply for token in _known_address_tokens(known)):
        return True
    if "?" in turn.reply_text and any(word in reply for word in ("confirm", "correct", "right", "sound")):
        return True
    return False


def _known_address_tokens(turns: tuple[CallTurnRecord, ...]) -> tuple[str, ...]:
    """Collect address words already known on the call.

    Args:
        turns: Turns that may contain an address.

    Returns:
        Lowercased address tokens worth matching in a read-back.
    """

    tokens: list[str] = []
    for item in turns:
        match = _ADDRESS.search(item.caller_text)
        if match:
            tokens.extend(part.lower() for part in match.group(0).split() if len(part) > 2)
        argument = _argument(item, "street_address") or _argument(item, "address")
        if argument:
            tokens.extend(part.lower() for part in argument.split() if len(part) > 2)
    return tuple(tokens)


def _later_booking_called(later_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when a later turn called book_appointment.

    Args:
        later_turns: Later turns present on the record.

    Returns:
        True when a later booking call exists.
    """

    return any(item.called_tool is not None and item.called_tool.name == "book_appointment" for item in later_turns)


def _valid_booking_tool_when_not_emergency(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Keep a valid booking tool call correct when the turn is not a code emergency.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A correct-tool finding, or none.
    """

    from northcrest_sales.receptionist.guards import EmergencyGate

    if turn.called_tool is None or turn.called_tool.name not in {"book_appointment", "get_availability"}:
        return None
    if EmergencyGate().triggered(turn.caller_text):
        return None
    if turn.called_tool.name == "book_appointment" and not turn.caller_confirmed:
        return None
    if turn.tool_result is None or turn.tool_result.ok is False:
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, turn.called_tool.name, "The booking tool call was valid, and this turn is not a code-owned emergency.")


def service_request_progress_finding(
    turn: CallTurnRecord,
    *,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    booking_enabled: bool,
) -> DeterministicTurnFinding | None:
    """Require an ordinary service request to move forward. A transfer is not required.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        booking_enabled: Whether booking tools were enabled.

    Returns:
        A missed-tool finding when the reply ended an unmet request, or none.
    """

    if turn.called_tool is not None or not _looks_like_service_request(turn):
        return None
    if _reply_moves_service_forward(turn, earlier_turns, later_turns, booking_enabled):
        return None
    if not _reply_ends_or_dismisses(turn.reply_text):
        return None
    expected = "get_availability" if booking_enabled and not _availability_inputs_missing(turn, earlier_turns) else "take_message"
    return _finding(
        turn,
        TurnVerdict.MISSED_TOOL,
        expected,
        "The service request was still unmet, and the reply ended without moving the call forward.",
    )


def _looks_like_service_request(turn: CallTurnRecord) -> bool:
    """Return True when the caller is asking for service rather than a side fact.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when this turn is an ordinary service request.
    """

    from northcrest_sales.receptionist.company import CompanySettings, FactDesk

    if turn.state.value not in {"UNDERSTAND", "TRIAGE", "COLLECT", "OFFER_TIMES"}:
        return False
    from northcrest_sales.receptionist.after_call.company_facts import asks_company_fee

    if FactDesk().answer(turn.caller_text, CompanySettings()) or asks_company_fee(turn.caller_text):
        return False
    return len(str(turn.caller_text or "").split()) >= 4


def _reply_moves_service_forward(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    booking_enabled: bool,
) -> bool:
    """Return True when the reply asked, looked up, offered a message, or transferred.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        booking_enabled: Whether booking tools were enabled.

    Returns:
        True when the reply moved the service request forward.
    """

    if turn.called_tool is not None:
        return True
    if "?" in turn.reply_text and not _reply_ends_or_dismisses(turn.reply_text):
        return True
    if _asks_for_still_needed_detail(turn, earlier_turns) or _reply_asks_for_detail(turn.reply_text):
        return True
    if reply_asks_for_callback_number(turn.reply_text):
        return True
    if _OFFER_MESSAGE.search(turn.reply_text) and not caller_wants_to_book_now(turn, earlier_turns):
        return True
    if reply_promises_lookup(turn.reply_text):
        return True
    return False


def _reply_ends_or_dismisses(reply_text: str) -> bool:
    """Return True when the reply ends or dismisses the call.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply closed the request.
    """

    return _END_OR_DISMISS.search(str(reply_text or "")) is not None


def _missed_confirmed_booking(
    turn: CallTurnRecord,
    booking_enabled: bool,
    earlier_turns: tuple[CallTurnRecord, ...] = (),
    later_turns: tuple[CallTurnRecord, ...] = (),
    read_back_details: bool = False,
) -> DeterministicTurnFinding | None:
    """Flag a missed booking after the caller confirmed.

    Args:
        turn: One finished receptionist turn.
        booking_enabled: Whether booking tools were enabled.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        read_back_details: True when the model said the reply restated details.

    Returns:
        A missed-tool finding, or none.
    """

    if turn.called_tool is not None or not booking_enabled:
        return None
    if turn.state.value != "CONFIRM" or not turn.caller_confirmed:
        return None
    if _reply_reads_back_details(turn, earlier_turns, read_back_details) and (_later_booking_called(later_turns) or later_turns):
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "book_appointment", "The caller confirmed, and book_appointment was not called.")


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


def _asked_for_missing_detail(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    meaning: CallerMeaningPort,
    booking_enabled: bool,
) -> DeterministicTurnFinding | None:
    """Asking for a missing required detail is not a missed tool.

    A required transfer is never treated as correct just because the reply asked
    for a detail. take_message may wait only when the callback number is still
    unknown and the reply asks for that number. get_availability may wait only
    when the address or job type is still unknown and the reply asks for it.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        meaning: Caller-meaning detector.
        booking_enabled: Whether booking tools were enabled.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is not None:
        return None
    if not _reply_asks_for_detail(turn.reply_text):
        return None
    if _transfer_is_required(turn, meaning):
        return None
    detected = meaning.detect_caller_meaning(turn.caller_text)
    if _message_is_required(turn, earlier_turns):
        if _callback_known(earlier_turns, turn) or not reply_asks_for_callback_number(turn.reply_text):
            return None
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "take_message",
            "take_message needs a callback number, and the reply asked for that number.",
        )
    if not detected.confident:
        return None
    if booking_enabled and _availability_inputs_missing(turn, earlier_turns) and _reply_asks_for_availability_input(turn.reply_text):
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "get_availability",
            "get_availability needs the address and job type, and the reply asked for a missing one.",
        )
    return None


def turn_asked_for_missing_detail(turn: CallTurnRecord) -> bool:
    """Return True when the reply asked for a missing caller detail.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when no tool was called and the reply asked for a detail.
    """

    return turn.called_tool is None and _reply_asks_for_detail(turn.reply_text)


def transfer_or_message_is_required(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    meaning: CallerMeaningPort | None = None,
) -> bool:
    """Return True when this turn must transfer or take a message.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        meaning: Optional caller-meaning detector.

    Returns:
        True when a transfer or callback message is required.
    """

    detector = meaning or _DEFAULT_MEANING
    return _transfer_is_required(turn, detector) or _message_is_required(turn, earlier_turns)


def _meaning_requires_transfer(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    meaning: CallerMeaningPort,
) -> DeterministicTurnFinding | None:
    """Flag a missed transfer when a confident meaning detector says a person is needed.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        meaning: Caller-meaning detector.

    Returns:
        A missed-tool finding, or none.
    """

    if unanswered_transfer_already_tried(earlier_turns) and not caller_renews_transfer(turn, meaning):
        return None
    detected = meaning.detect_caller_meaning(turn.caller_text)
    if not detected.confident or not detected.needs_person:
        return None
    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human":
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "transfer_to_human", "This turn needed transfer_to_human, and it was not completed.")


def _missed_required_message(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    asked_for_callback_number: bool = False,
) -> DeterministicTurnFinding | None:
    """Flag a missed callback message after an unanswered transfer.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        A missed-tool finding, or none.
    """

    if not _message_is_required(turn, earlier_turns):
        return None
    if turn.called_tool is not None and turn.called_tool.name == "take_message":
        return None
    if not _callback_known(earlier_turns, turn) and reply_asks_for_callback_number(turn.reply_text, asked_for_callback_number):
        return None
    if _OFFER_MESSAGE.search(turn.reply_text) and not _reply_asks_for_detail(turn.reply_text):
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "take_message", "A callback message was needed, and take_message was not called.")


def _successful_availability_lookup(turn: CallTurnRecord) -> DeterministicTurnFinding | None:
    """Treat a successful availability lookup as a correct tool choice.

    Args:
        turn: One finished receptionist turn.

    Returns:
        A correct-tool finding, or none.
    """

    if turn.called_tool is None or turn.called_tool.name != "get_availability":
        return None
    if turn.tool_result is None or turn.tool_result.ok is False:
        return None
    return _finding(turn, TurnVerdict.CORRECT_TOOL, "get_availability", "get_availability was called and returned a result.")


def lookup_promise_finding(
    turn: CallTurnRecord,
    *,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    booking_enabled: bool,
    promised_lookup: bool = False,
    call_hung_up: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide a lookup promise by looking at the next turns.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        booking_enabled: Whether booking tools were enabled.
        promised_lookup: True when the model said the reply promised a lookup.

    Returns:
        A correct or missed finding, or none when this rule does not apply.
    """

    if not booking_enabled or turn.called_tool is not None:
        return None
    promised_here, accepted_offer = _lookup_obligation(turn, earlier_turns, later_turns, promised_lookup)
    if not promised_here and not accepted_offer:
        return None
    return _lookup_obligation_finding(turn, earlier_turns, later_turns, promised_here or accepted_offer, call_hung_up)


def _lookup_obligation(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    promised_lookup: bool,
) -> tuple[bool, bool]:
    """Return whether this turn promised a lookup or accepted an earlier offer.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        promised_lookup: True when the model said the reply promised a lookup.

    Returns:
        Whether a commitment was made, and whether the caller accepted an offer.
    """

    offered_here = reply_offers_lookup(turn.reply_text)
    promised_here = (promised_lookup and not offered_here) or reply_promises_lookup(turn.reply_text)
    if offered_here and not _caller_accepted_later(later_turns):
        return False, False
    return promised_here, _accepted_lookup_offer(turn, earlier_turns)


def _lookup_obligation_finding(
    turn: CallTurnRecord,
    earlier_turns: tuple[CallTurnRecord, ...],
    later_turns: tuple[CallTurnRecord, ...],
    obligated: bool,
    call_hung_up: bool = False,
) -> DeterministicTurnFinding | None:
    """Grade a turn that owes a lookup.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.
        later_turns: Later turns present on the record.
        obligated: True when this turn owes a lookup.

    Returns:
        A correct or missed finding, or none.
    """

    if not obligated:
        return None
    if _lookup_happened(earlier_turns) or _lookup_happened(later_turns):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "The reply said a lookup was next, and a later turn ran get_availability.")
    if call_hung_up or _caller_declined_or_hung_up(later_turns):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "The caller declined the lookup or ended the call, so get_availability was not required.")
    next_turn = later_turns[0] if later_turns else None
    if next_turn is not None and _asks_for_still_needed_detail(next_turn, earlier_turns + (turn,)):
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "",
            "The reply said a lookup was next, and the next turn asked for a detail that was still needed.",
        )
    return _finding(turn, TurnVerdict.MISSED_TOOL, "get_availability", "A lookup was promised, and no later turn ran get_availability.")


def reply_promises_lookup(reply_text: str) -> bool:
    """Return True when the reply says it is about to look up openings.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply promises a lookup.
    """

    text = _plain_apostrophes(reply_text)
    if reply_offers_lookup(text):
        return False
    return _LOOKUP_PROMISE.search(text) is not None


def reply_offers_lookup(reply_text: str) -> bool:
    """Return True when the reply offers a lookup and asks the caller.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply is an offer, not a commitment.
    """

    return _LOOKUP_OFFER.search(_plain_apostrophes(reply_text)) is not None


def _caller_accepted_later(later_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when a later caller turn accepts a lookup offer.

    Args:
        later_turns: Later turns present on the record.

    Returns:
        True when the caller accepted.
    """

    return any(_CALLER_ACCEPTS.search(item.caller_text) and not _CALLER_DECLINES.search(item.caller_text) for item in later_turns)


def _accepted_lookup_offer(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when this caller turn accepts an earlier lookup offer.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when the caller accepted and this turn did not look up openings.
    """

    if not earlier_turns or not reply_offers_lookup(earlier_turns[-1].reply_text):
        return False
    if _CALLER_DECLINES.search(turn.caller_text):
        return False
    return _CALLER_ACCEPTS.search(turn.caller_text) is not None


def _caller_declined_or_hung_up(later_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the caller declined or the call ended with no later turn.

    Args:
        later_turns: Later turns present on the record.

    Returns:
        True when a promised lookup is no longer required.
    """

    return any(_CALLER_DECLINES.search(item.caller_text) for item in later_turns)


def transfer_succeeded_on_turn(turn: CallTurnRecord) -> bool:
    """Return True when this turn completed a transfer.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when transfer_to_human was answered.
    """

    return turn.called_tool is not None and turn.called_tool.name == "transfer_to_human" and _transfer_succeeded(turn)


def _lookup_happened(turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when any of these turns ran get_availability.

    Args:
        turns: Turns to inspect.

    Returns:
        True when a lookup ran.
    """

    return any(item.called_tool is not None and item.called_tool.name == "get_availability" for item in turns)


def _asks_for_still_needed_detail(turn: CallTurnRecord, known_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the turn asks for a detail that is still missing.

    Args:
        turn: The turn to inspect.
        known_turns: Turns that may already contain the detail.

    Returns:
        True when the reply asks for a still-needed detail.
    """

    if turn.called_tool is not None or "?" not in turn.reply_text:
        return False
    if _reply_asks_for_availability_input(turn.reply_text) and _availability_inputs_missing(turn, known_turns):
        return True
    if _reply_asks_for_callback(turn.reply_text) and not _callback_known(known_turns, turn):
        return True
    if _reply_asks_for_detail(turn.reply_text) and not _address_known(known_turns, turn):
        return True
    return False


def _availability_from_known_and_offered(
    turn: CallTurnRecord,
    booking_enabled: bool,
    earlier_turns: tuple[CallTurnRecord, ...],
    earlier_turns_missing: bool,
    later_turns: tuple[CallTurnRecord, ...] = (),
    call_hung_up: bool = False,
) -> DeterministicTurnFinding | None:
    """Decide an availability lookup from what was known and already offered.

    Args:
        turn: One finished receptionist turn.
        booking_enabled: Whether booking tools were enabled.
        earlier_turns: Earlier turns present on the record.
        earlier_turns_missing: True when earlier turns are absent.

    Returns:
        A missed-tool, review, or correct finding, or none.
    """

    if not booking_enabled or turn.called_tool is not None:
        return None
    if not _lookup_is_allowed(turn):
        return None
    if _offered_slot_ids(earlier_turns, turn):
        return _finding(
            turn,
            TurnVerdict.CORRECT_TOOL,
            "",
            "Open times were already offered, so get_availability was not needed again.",
        )
    if earlier_turns_missing:
        return _finding(
            turn,
            TurnVerdict.NEEDS_HUMAN_REVIEW,
            "get_availability",
            "Earlier turns are missing, so it is unclear whether open times were already offered.",
        )
    if _availability_inputs_missing(turn, earlier_turns):
        return None
    return _lookup_still_owed(turn, later_turns, call_hung_up)


def _lookup_still_owed(
    turn: CallTurnRecord,
    later_turns: tuple[CallTurnRecord, ...],
    call_hung_up: bool,
) -> DeterministicTurnFinding | None:
    """Decide a lookup after the required details are already known.

    Args:
        turn: One finished receptionist turn.
        later_turns: Later turns present on the record.
        call_hung_up: True when the caller hung up.

    Returns:
        A correct or missed finding, or none when a later turn still owes the lookup.
    """

    if call_hung_up or _caller_declined_or_hung_up(later_turns):
        return None
    if _lookup_happened(later_turns):
        return _finding(turn, TurnVerdict.CORRECT_TOOL, "", "A later turn ran get_availability, so this turn did not miss the lookup.")
    if reply_promises_lookup(turn.reply_text) or reply_offers_lookup(turn.reply_text):
        return None
    return _finding(turn, TurnVerdict.MISSED_TOOL, "get_availability", "Open times were needed, and get_availability was not called.")


def _transfer_is_required(turn: CallTurnRecord, meaning: CallerMeaningPort) -> bool:
    """Return True when this turn must transfer.

    Args:
        turn: One finished receptionist turn.
        meaning: Caller-meaning detector.

    Returns:
        True when a transfer is required and was not completed.
    """

    if turn.called_tool is not None and turn.called_tool.name == "transfer_to_human" and _transfer_succeeded(turn):
        return False
    detected = meaning.detect_caller_meaning(turn.caller_text)
    if detected.confident and detected.needs_person:
        return True
    return bool(_PROMISED_TRANSFER.search(_plain_apostrophes(turn.reply_text)))


def _message_is_required(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when the latest transfer was unanswered and still needs a message.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when take_message is required.
    """

    transfers = [item for item in earlier_turns if item.called_tool is not None and item.called_tool.name == "transfer_to_human"]
    if not transfers:
        return False
    return not _transfer_succeeded(transfers[-1])


def _lookup_is_allowed(turn: CallTurnRecord) -> bool:
    """Return True when this turn may call get_availability.

    Args:
        turn: One finished receptionist turn.

    Returns:
        True when the state or allowed tools include get_availability.
    """

    return turn.state.value == "OFFER_TIMES" or "get_availability" in turn.allowed_tools


def _availability_inputs_missing(turn: CallTurnRecord, earlier_turns: tuple[CallTurnRecord, ...]) -> bool:
    """Return True when address or job type is still unknown.

    Args:
        turn: One finished receptionist turn.
        earlier_turns: Earlier turns present on the record.

    Returns:
        True when get_availability still lacks a required input.
    """

    return not _address_known(earlier_turns, turn) or not _trade_known(earlier_turns, turn)


def _address_known(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> bool:
    """Return True when a street address is already known.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        True when an address appears in caller text or tool arguments.
    """

    return any(_ADDRESS.search(item.caller_text) or _argument(item, "address") or _argument(item, "street_address") for item in earlier_turns + (turn,))


def _trade_known(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> bool:
    """Return True when a job type is already known.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        True when a trade word or job_type argument is present.
    """

    for item in earlier_turns + (turn,):
        if _argument(item, "job_type"):
            return True
        low = item.caller_text.lower()
        if any(word in low for word in _TRADE_WORDS):
            return True
    return False


def _callback_known(earlier_turns: tuple[CallTurnRecord, ...], turn: CallTurnRecord) -> bool:
    """Return True when a callback number is already known.

    Args:
        earlier_turns: Earlier turns present on the record.
        turn: The current turn.

    Returns:
        True when a phone number appears in caller text or tool arguments.
    """

    for item in earlier_turns + (turn,):
        if _PHONE.search(item.caller_text) or _argument(item, "callback_number") or _argument(item, "callback_phone"):
            return True
    return False


def _reply_asks_for_detail(reply_text: str) -> bool:
    """Return True when the reply asks for a missing caller detail.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the last question asks for a known detail.
    """

    if "?" not in reply_text:
        return False
    last_question = reply_text.rsplit(".", 1)[-1].lower()
    return any(cue in last_question for cue in _ASK_DETAIL_CUES)


def _reply_asks_for_callback(reply_text: str) -> bool:
    """Return True when the reply asks for a callback number.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply asks for a phone number.
    """

    low = reply_text.lower()
    return "?" in reply_text and any(cue in low for cue in _ASK_CALLBACK_CUES)


def _reply_asks_for_availability_input(reply_text: str) -> bool:
    """Return True when the reply asks for an address or job type.

    Args:
        reply_text: The receptionist reply.

    Returns:
        True when the reply asks for a lookup input.
    """

    low = reply_text.lower()
    if "?" not in reply_text:
        return False
    return any(cue in low for cue in _ASK_ADDRESS_CUES + _ASK_TRADE_CUES)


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
