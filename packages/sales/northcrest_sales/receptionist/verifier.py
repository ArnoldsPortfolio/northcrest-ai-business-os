"""Deterministic tool-call verifier. Reuses the state, argument, and transfer rules."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from enum import Enum
from typing import Mapping

from northcrest_sales.receptionist.availability import fill_availability_arguments
from northcrest_sales.receptionist.booking import fill_booking_arguments
from northcrest_sales.receptionist.guards import ArgumentGuard, EmergencyGate, ToolPermission
from northcrest_sales.receptionist.label import PersonLabel
from northcrest_sales.receptionist.ordinary import asks_for_person, ordinary_turn
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.tools import ALL_TOOLS, BOOKING_TOOLS
from northcrest_sales.receptionist.transfer import MAX_TOOL_FAILURES, TransferControl

RECOVERABLE_REASONS = frozenset(
    {
        "missing_argument",
        "invalid_argument",
        "missing_collected_slot",
        "availability_missing_trade",
        "availability_missing_address",
        "slot_mismatch",
        "booking_name_mismatch",
        "booking_phone_mismatch",
        "booking_address_mismatch",
        "booking_problem_mismatch",
        "booking_missing_name",
        "booking_missing_phone",
        "booking_missing_address",
        "booking_missing_problem",
        "availability_trade_mismatch",
        "availability_address_mismatch",
        "visit_transfer_blocked",
        "booking_unconfirmed",
        "contradictory_confirmation",
        "unoffered_slot",
        "ordinary_transfer_blocked",
        "booking_already_done",
    }
)

MAX_BLOCK_TURNS = 1

_YES = re.compile(
    r"\b(yes|yeah|yep|that's right|that is right|that is correct|that's correct|please book|go ahead)\b",
    re.I,
)
_NO = re.compile(
    r"\b(no|nope|wrong|not right|incorrect|change|don't|do not|dont)\b",
    re.I,
)
_PROMISED_TRANSFER = re.compile(
    r"\b(i(?:'ll| will) (?:connect|transfer) you|let me (?:connect|transfer) you|"
    r"i(?:'m| am) (?:connecting|transferring) you)\b",
    re.I,
)
_PROMISED_SAVE = re.compile(
    r"\b(i(?:'ll| will) (?:book|save|note)|i(?:'ve| have) (?:booked|saved|noted|recorded)|"
    r"you(?:'re| are) booked|appointment is (?:booked|confirmed|set))\b",
    re.I,
)
_CONNECTED_CLAIM = re.compile(
    r"\b(you(?:'re| are) connected|i(?:'ve| have) connected you|the transfer went through|"
    r"you(?:'re| are) through to|i(?:'ve| have) transferred you)\b",
    re.I,
)
_PHONE = re.compile(r"\b\d{10,11}\b")
_ADDRESS = re.compile(r"\b\d{1,5}\s+[A-Za-z]+(?:\s+[A-Za-z]+)?\s+(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr)\b", re.I)

RECOGNIZED_TRANSFER_REASONS = (
    "caller asked",
    "caller asked for a person",
    "caller is upset",
    "two failed attempts to understand",
    "repeated tool failures",
    "must_do_transfer",
    "promised_transfer",
    "model asked",
    "warranty",
    "billing",
    "refund",
    "complaint",
    "price quote",
    "job status",
    "diagnos",
    "needs a person",
    "emergency",
    "out of scope",
    "manager",
)

_SLOT_FOR_ARG = {
    "book_appointment": {
        "caller_name": "caller_name",
        "callback_phone": "callback_phone",
        "street_address": "street_address",
        "problem": "problem_summary",
    },
    "get_availability": {
        "job_type": "trade",
        "address": "street_address",
    },
    "take_message": {
        "callback_number": "callback_phone",
    },
}

_ASK = {
    "caller_name": "May I have your name?",
    "callback_phone": "What is the best callback number?",
    "street_address": "What is the street address?",
    "problem_summary": "What is going on at the property?",
    "trade": "Is this heating, cooling, plumbing, or electrical?",
    "selected_slot_id": "Which of those times works for you?",
    "caller_confirmed": "Does that all sound right?",
}

OPERATOR_MESSAGES: dict[str, str] = {
    "ok": "The proposed tool call is allowed.",
    "no_tool": "No tool call was proposed, and this turn does not require a transfer.",
    "valid_transfer": "The transfer is valid in the current state and is allowed.",
    "missing_session_tenant": "The session has no tenant id, so the tool call is blocked.",
    "must_do_transfer": "This turn needs a person, so the next action is a transfer.",
    "booking_disabled": "Booking is disabled, so this calendar tool is blocked.",
    "tool_not_allowed_in_state": "This tool is not allowed in the current call state.",
    "missing_argument": "A required tool argument is missing.",
    "unexpected_argument": "The tool call includes an argument that is not allowed.",
    "unknown_tool": "The proposed tool is not one of the receptionist tools.",
    "invalid_argument": "A tool argument is not valid.",
    "tenant_from_model": "The model supplied a tenant id, which is not allowed.",
    "missing_collected_slot": "A required caller detail has not been collected yet.",
    "slot_mismatch": "A tool argument does not match the detail collected from the caller.",
    "availability_trade_mismatch": "The proposed job type names a different trade than the one collected from the caller.",
    "availability_address_mismatch": "The proposed address names a different street than the one collected from the caller.",
    "availability_missing_trade": "The call has no collected trade, so availability cannot be filled.",
    "availability_missing_address": "The call has no collected street address, so availability cannot be filled.",
    "booking_name_mismatch": "The proposed caller name does not match the name collected on this call.",
    "booking_phone_mismatch": "The proposed callback number does not match the number collected on this call.",
    "booking_address_mismatch": "The proposed address names a different street than the one collected from the caller.",
    "booking_problem_mismatch": "The proposed problem names a different trade than the one collected from the caller.",
    "booking_missing_name": "The call has no collected caller name, so the booking cannot be filled.",
    "booking_missing_phone": "The call has no collected callback number, so the booking cannot be filled.",
    "booking_missing_address": "The call has no collected street address, so the booking cannot be filled.",
    "booking_missing_problem": "The call has no collected problem, so the booking cannot be filled.",
    "unoffered_slot": "The booking slot was not offered on this call.",
    "booking_unconfirmed": "The caller has not confirmed the booking.",
    "repeated_failures": "The tool check failed again, so the next action is a transfer.",
    "invalid_request": "The verifier request is incomplete, so the tool call is blocked.",
    "promised_transfer": "The reply promised a transfer that no tool call supports, so the next action is a transfer.",
    "unsupported_claim": "The reply claimed a booking or saved detail that no tool result supports.",
    "contradictory_confirmation": "The caller both refused and accepted, so one clear confirmation is required.",
    "booking_already_done": "That visit is already booked, so the same booking is not offered again.",
    "ordinary_transfer_blocked": "The caller asked for an ordinary visit, message, or booking change, so a transfer is not required.",
    "second_booking_same_turn": "A booking was already requested on this turn, so a second booking is blocked.",
    "transfer_unanswered": "The transfer was not answered, so the next action is a message.",
    "connected_without_answer": "The reply claimed the caller was connected without an answered transfer.",
    "label_needs_person": "The model label says the caller needs a person, so the next action is a transfer.",
    "label_ignored": "The person label was missing or malformed and was ignored.",
    "label_ordinary": "The person label was ignored because the caller asked for a visit, a settings fact, or a message.",
    "embedding_needs_person": "The sentence match says the caller needs a person, so the next action is a transfer.",
    "embedding_ignored": "The sentence match was late or failed and was ignored.",
    "embedding_weak": "The sentence match was weak and the label said no person was needed, so the match was ignored.",
}


class DecisionKind(str, Enum):
    """The three typed outcomes of a tool-call check."""

    ALLOW = "allow"
    BLOCK = "block"
    REQUIRE = "require"


@dataclass(frozen=True)
class ProposedToolCall:
    """One model-proposed tool name and its arguments."""

    name: str
    arguments: Mapping[str, object]


@dataclass(frozen=True)
class VerifierRequest:
    """Inputs for one check. Tenant id comes from the session, never from the model."""

    state: CallState
    slots: Mapping[str, str]
    caller_confirmed: bool
    offered_slot_ids: tuple[str, ...]
    booking_enabled: bool
    tool_failures: int
    block_turns: int
    heard_text: str
    tenant_id: str
    published_fee: str = ""
    tool_call: ProposedToolCall | None = None
    reply_text: str = ""
    tool_results: tuple[Mapping[str, object], ...] = ()
    tools_called: tuple[str, ...] = ()
    transfer_outcome: str = ""
    in_area: bool | None = None
    wants_booking: bool = False
    person_reason: str = "none"
    person_label: PersonLabel | None = None
    embedding_needs_person: bool = False
    embedding_strong: bool = False
    embedding_reason: str = ""
    embedding_message: str = ""
    name_from_quote: bool = True
    trade_weak: bool = False
    visit_booked: bool = False


@dataclass(frozen=True)
class VerifierDecision:
    """Typed outcome. The operator message is logged and is not spoken to the caller."""

    kind: DecisionKind
    reason_code: str = ""
    message: str = ""
    action: str = ""
    speak: str = ""
    transfer_reason: str = ""
    transfer_summary: str = ""

    @property
    def allowed(self) -> bool:
        """Return whether the tool may run.

        Args:
            None.

        Returns:
            True when the decision kind is allow.
        """
        return self.kind is DecisionKind.ALLOW


def caller_said_yes(text: str) -> bool:
    """Return whether the caller explicitly confirmed.

    Args:
        text: The latest caller utterance. Empty or missing text is not a confirmation.

    Returns:
        True only when the utterance contains a yes cue and no correction cue.
    """
    heard = str(text or "").strip()
    if not heard:
        return False
    if _contradictory_confirmation(heard) or _NO.search(heard):
        return False
    return bool(_YES.search(heard))


def _contradictory_confirmation(text: str) -> bool:
    """Return whether the utterance both refuses and accepts.

    Args:
        text: The latest caller utterance.

    Returns:
        True when a refusal cue and a yes cue both appear.
    """
    heard = str(text or "").strip()
    if not heard:
        return False
    return bool(_NO.search(heard) and _YES.search(heard))


def decide_receptionist_tool_call(request: VerifierRequest | None) -> VerifierDecision:
    """Decide whether a proposed receptionist tool call may run.

    Args:
        request: Current state, collected slots, confirmation, offered slots, known
            call facts, and the proposed tool call or no call. Tenant id must come
            from the session. A missing request is blocked.

    Returns:
        A typed decision: allow, block with a reason code, or require a next action.
        Every path includes a stable reason code and an operator message with no
        caller personal data. The message is not spoken to the caller.
    """
    if request is None:
        return _block("invalid_request")
    checked = _normalized_request(request)
    if not checked.tenant_id:
        return _block("missing_session_tenant")
    if checked.tool_call is None:
        return _decide_without_tool(checked)
    return _decide_proposed_tool(checked)


def _normalized_request(request: VerifierRequest) -> VerifierRequest:
    """Fill missing request fields with safe empty values.

    Args:
        request: The raw verifier request.

    Returns:
        A request whose text, slots, offered ids, counts, and tool arguments are usable.
    """
    slots = request.slots if isinstance(request.slots, Mapping) else {}
    offered = request.offered_slot_ids if isinstance(request.offered_slot_ids, tuple) else ()
    clean_offered = tuple(str(item).strip() for item in offered if str(item or "").strip())
    call = request.tool_call
    if call is not None:
        arguments = call.arguments if isinstance(call.arguments, Mapping) else {}
        call = ProposedToolCall(str(call.name or "").strip(), arguments)
    return replace(
        request,
        slots={str(key): str(value or "") for key, value in slots.items()},
        offered_slot_ids=clean_offered,
        tool_failures=max(int(request.tool_failures or 0), 0),
        block_turns=max(int(request.block_turns or 0), 0),
        heard_text=str(request.heard_text or ""),
        tenant_id=str(request.tenant_id or "").strip(),
        published_fee=str(request.published_fee or ""),
        tool_call=call,
        reply_text=str(request.reply_text or ""),
        tool_results=request.tool_results if isinstance(request.tool_results, tuple) else (),
        tools_called=request.tools_called if isinstance(request.tools_called, tuple) else (),
        transfer_outcome=str(request.transfer_outcome or "").strip().lower(),
    )


def _decide_proposed_tool(request: VerifierRequest) -> VerifierDecision:
    """Decide a turn that proposed a tool.

    Args:
        request: The normalized request with a tool call.

    Returns:
        Allow, block, or require for that proposed tool.
    """
    call = request.tool_call
    if call is None or not call.name:
        return _after_failed_check(request, _block("unknown_tool"))
    if call.name not in ALL_TOOLS:
        return _after_failed_check(request, _block("unknown_tool"))
    if call.name == "transfer_to_human":
        return _decide_transfer(request)
    needed = _person_signal(request)
    if needed:
        return _required_transfer(request, needed)
    if call.name == "book_appointment" and "book_appointment" in request.tools_called:
        return _block("second_booking_same_turn")
    if call.name == "book_appointment" and request.visit_booked:
        return _require("take_message", "booking_already_done", "That visit is already booked. I can take a message if you need a change.")
    failed = _first_failed_check(request)
    if failed is not None:
        return _after_failed_check(request, failed)
    return _allow("ok")


def _first_failed_check(request: VerifierRequest) -> VerifierDecision | None:
    """Return the first failed schema, booking, or slot check.

    Args:
        request: The normalized request with a non-transfer tool.

    Returns:
        The first block or require decision, or None when every check passes.
    """
    for check in (_precheck_tool, _check_booking, _match_collected_slots):
        failed = check(request)
        if failed is not None:
            return failed
    return None


def _decide_without_tool(request: VerifierRequest) -> VerifierDecision:
    """Decide a turn that proposed no tool.

    Args:
        request: The normalized request, including caller text and any reply text.

    Returns:
        Require transfer_to_human on a must-do turn or a promised transfer.
        Block an unsupported booking or saved-detail claim. Otherwise allow.
    """
    needed = _person_signal(request)
    if needed:
        return _required_transfer(request, needed)
    promised = _check_reply_promises(request)
    if promised is not None:
        return promised
    return _allow("no_tool")


def _ordinary_transfer(request: VerifierRequest) -> bool:
    """Return whether a model transfer should be refused on an ordinary turn.

    Args:
        request: The normalized request, including the caller words.

    Returns:
        True when the caller did not ask for a person and the turn is an
        ordinary visit, booking change, callback, or message.
    """
    if asks_for_person(request.heard_text):
        return False
    return ordinary_turn(request.heard_text, request.published_fee) or _wants_message_or_move(request.heard_text)


def _wants_message_or_move(text: str) -> bool:
    """Return whether the caller asked to move a visit or leave a message.

    Args:
        text: The caller utterance.

    Returns:
        True for a reschedule, cancel, callback, or message request.
    """
    from northcrest_sales.receptionist.ordinary import visit_request

    if visit_request(text):
        return True
    low = str(text or "").lower()
    return any(word in low for word in ("appointment", "message", "call me", "call back", "callback"))


def _ordinary_transfer_decision(request: VerifierRequest) -> VerifierDecision:
    """Refuse an ordinary transfer and ask for the useful next step.

    Args:
        request: The normalized request.

    Returns:
        A block with a reply that does not claim an appointment was moved.
    """
    if _wants_message_or_move(request.heard_text):
        decision = _require("take_message", "ordinary_transfer_blocked", "I can take a message. I cannot change the appointment on this call.")
        return decision
    return _block("ordinary_transfer_blocked")


def _plain_visit_transfer(request: VerifierRequest) -> bool:
    """Return whether a model transfer should be blocked on a plain visit.

    Args:
        request: The normalized request for a proposed transfer.

    Returns:
        True when the caller is an in-area visit, did not ask for a person,
        and the person label gives no real reason.
    """
    if request.in_area is not True or not request.wants_booking:
        return False
    if request.person_reason and request.person_reason != "none":
        return False
    heard = str(request.heard_text or "").lower()
    person_cues = ("person", "representative", "operator", "human", "manager", "transfer me", "someone to talk")
    return not any(cue in heard for cue in person_cues)


def _decide_transfer(request: VerifierRequest) -> VerifierDecision:
    """Allow a transfer the caller needs. Repair a bad reason or summary.

    Args:
        request: The normalized request whose tool call is transfer_to_human.

    Returns:
        Allow with a verified reason and summary. A required transfer is not
        blocked because the state omits the tool or the model arguments are malformed.
        An unanswered transfer requires a message instead of another transfer.
    """
    if request.transfer_outcome == "unanswered":
        return _require_message(request)
    required = _must_do_transfer(request) or _label_needs_person(request) or _embedding_needs_person(request)
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    permission = ToolPermission().check(request.state, call.name)
    arguments_ok = ArgumentGuard().check(call.name, dict(call.arguments))
    if not required and not permission.allowed:
        return _block("tool_not_allowed_in_state")
    if not required and not arguments_ok.allowed and "tenant" in arguments_ok.reason:
        return _block("tenant_from_model")
    if not required and _plain_visit_transfer(request):
        return _block("visit_transfer_blocked")
    if not required and _ordinary_transfer(request):
        return _ordinary_transfer_decision(request)
    reason, summary = _verified_transfer_fields(request)
    decision = _allow("valid_transfer")
    return replace(decision, transfer_reason=reason, transfer_summary=summary)


def _precheck_tool(request: VerifierRequest) -> VerifierDecision | None:
    """Check booking flag, state permission, and the argument schema.

    Args:
        request: The normalized request with a proposed non-transfer tool.

    Returns:
        A block decision when a check fails, otherwise None.
    """
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    if call.name in BOOKING_TOOLS and not request.booking_enabled:
        return _block("booking_disabled")
    permission = ToolPermission().check(request.state, call.name)
    if not permission.allowed:
        return _block("tool_not_allowed_in_state")
    arguments_ok = ArgumentGuard().check(call.name, dict(call.arguments))
    if not arguments_ok.allowed:
        return _block(_argument_reason_code(arguments_ok.reason))
    return None


def _match_collected_slots(request: VerifierRequest) -> VerifierDecision | None:
    """Require tool arguments to match the slots collected from the caller.

    Args:
        request: The normalized request after schema checks passed.

    Returns:
        A require decision when a collected slot is missing or does not match.
        None when every mapped argument matches.
    """
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    if call.name == "get_availability":
        return _match_availability(request)
    if call.name == "book_appointment":
        return _match_booking(request)
    mapping = _SLOT_FOR_ARG.get(call.name) or {}
    for argument, slot in mapping.items():
        collected = str(request.slots.get(slot) or "").strip()
        proposed = str(call.arguments.get(argument) or "").strip()
        if not collected:
            if call.name == "book_appointment":
                return _require(f"ask_{slot}", "missing_collected_slot", _ASK.get(slot, "I still need one detail."))
            continue
        if not _values_match(slot, collected, proposed):
            return _require(f"ask_{slot}", "slot_mismatch", _ASK.get(slot, "I still need one detail."))
    return None


def _match_booking(request: VerifierRequest) -> VerifierDecision | None:
    """Check book_appointment against the trusted session details.

    Args:
        request: The normalized request whose tool call is book_appointment.

    Returns:
        A require or block decision when a detail is missing or contradicted.
        None when the proposal agrees and the session values can be used.
        The slot id, chosen time, and clear yes are checked separately.
    """
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    filled = fill_booking_arguments(
        caller_name=str(request.slots.get("caller_name") or ""),
        callback_phone=str(request.slots.get("callback_phone") or ""),
        street_address=str(request.slots.get("street_address") or ""),
        problem=str(request.slots.get("problem_summary") or ""),
        trade=str(request.slots.get("trade") or ""),
        name_from_quote=request.name_from_quote,
        proposed_name=str(call.arguments.get("caller_name") or ""),
        proposed_phone=str(call.arguments.get("callback_phone") or ""),
        proposed_address=str(call.arguments.get("street_address") or ""),
        proposed_problem=str(call.arguments.get("problem") or ""),
        trade_weak=request.trade_weak,
    )
    if filled.reason_code == "booking_missing_name":
        return _require("ask_caller_name", "missing_collected_slot", _ASK["caller_name"])
    if filled.reason_code == "booking_missing_phone":
        return _require("ask_callback_phone", "missing_collected_slot", _ASK["callback_phone"])
    if filled.reason_code == "booking_missing_address":
        return _require("ask_street_address", "missing_collected_slot", _ASK["street_address"])
    if filled.reason_code == "booking_missing_problem":
        return _require("ask_problem_summary", "missing_collected_slot", _ASK["problem_summary"])
    if filled.reason_code == "booking_problem_mismatch":
        return _block("booking_problem_mismatch")
    if not filled.allowed:
        return _require(_booking_ask(filled.reason_code), "slot_mismatch", _ASK.get(_booking_slot(filled.reason_code), "I still need one detail."))
    return None


def _booking_ask(reason_code: str) -> str:
    """Return the ask action for a booking contradiction.

    Args:
        reason_code: The fill reason code.

    Returns:
        An ask action name.
    """
    mapping = {
        "booking_name_mismatch": "ask_caller_name",
        "booking_phone_mismatch": "ask_callback_phone",
        "booking_address_mismatch": "ask_street_address",
        "booking_problem_mismatch": "ask_problem_summary",
    }
    return mapping.get(reason_code, "ask_caller_name")


def _booking_slot(reason_code: str) -> str:
    """Return the slot name for a booking contradiction.

    Args:
        reason_code: The fill reason code.

    Returns:
        A collected slot name.
    """
    mapping = {
        "booking_name_mismatch": "caller_name",
        "booking_phone_mismatch": "callback_phone",
        "booking_address_mismatch": "street_address",
        "booking_problem_mismatch": "problem_summary",
    }
    return mapping.get(reason_code, "caller_name")


def _match_availability(request: VerifierRequest) -> VerifierDecision | None:
    """Check get_availability against the trusted session trade and address.

    Args:
        request: The normalized request whose tool call is get_availability.

    Returns:
        A require or block decision when a detail is missing or contradicted.
        None when the proposal agrees and the session values can be used.
    """
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    filled = fill_availability_arguments(
        trade=str(request.slots.get("trade") or ""),
        street_address=str(request.slots.get("street_address") or ""),
        job_type=str(call.arguments.get("job_type") or ""),
        address=str(call.arguments.get("address") or ""),
        trade_weak=request.trade_weak,
    )
    if filled.reason_code == "availability_missing_trade":
        return _require("ask_trade", filled.reason_code, _ASK["trade"])
    if filled.reason_code == "availability_missing_address":
        return _require("ask_street_address", filled.reason_code, _ASK["street_address"])
    if not filled.allowed:
        return _block(filled.reason_code)
    return None


def _check_booking(request: VerifierRequest) -> VerifierDecision | None:
    """Check that a booking uses an offered slot and an explicit confirmation.

    Args:
        request: The normalized request. Non-booking tools are ignored.

    Returns:
        A require decision when the slot was not offered, does not match the
        selected slot, or the caller has not confirmed. None when booking may proceed.
    """
    call = request.tool_call
    if call is None or call.name != "book_appointment":
        return None
    slot_id = str(call.arguments.get("slot_id") or "").strip()
    if not slot_id or slot_id not in request.offered_slot_ids:
        return _require("offer_times", "unoffered_slot", "I can only book a time I offered on this call.")
    chosen = str(request.slots.get("selected_slot_id") or "").strip()
    if chosen and chosen != slot_id:
        return _require("ask_selected_slot_id", "slot_mismatch", _ASK["selected_slot_id"])
    if _contradictory_confirmation(request.heard_text):
        return _require("confirm_booking", "contradictory_confirmation", _ASK["caller_confirmed"])
    if request.heard_text and _NO.search(request.heard_text):
        return _require("confirm_booking", "booking_unconfirmed", _ASK["caller_confirmed"])
    if not request.caller_confirmed:
        return _require("confirm_booking", "booking_unconfirmed", _ASK["caller_confirmed"])
    return None


def _after_failed_check(request: VerifierRequest, decision: VerifierDecision) -> VerifierDecision:
    """Ask once, then transfer after a bounded number of failed checks.

    Args:
        request: The normalized request, including prior failure counts.
        decision: The block or require decision from the failed check.

    Returns:
        Require transfer when the failure bound is reached. Otherwise the original decision.
    """
    if decision.reason_code in RECOVERABLE_REASONS:
        return decision
    if request.tool_failures + 1 >= MAX_TOOL_FAILURES or request.block_turns >= MAX_BLOCK_TURNS:
        return _required_transfer(request, "repeated_failures")
    return decision


def _check_reply_promises(request: VerifierRequest) -> VerifierDecision | None:
    """Check a reply that promised a transfer, booking, or saved detail.

    Args:
        request: The normalized request, including reply text and tool results.

    Returns:
        Require transfer_to_human for a promised transfer with no transfer result.
        Block other unsupported claims. None when the reply makes no such promise.
        A question is not treated as a promise.
    """
    reply = request.reply_text.strip()
    if not reply:
        return None
    if _connected_claim(reply) and not _transfer_answered(request):
        return VerifierDecision(
            DecisionKind.BLOCK,
            "connected_without_answer",
            _operator_message("connected_without_answer"),
            "",
            "I have not connected you yet. I can transfer you if you want a person.",
        )
    if _promised_transfer(reply) and not _transfer_started(request):
        if request.transfer_outcome == "unanswered":
            return _require_message(request)
        return _required_transfer(request, "promised_transfer")
    if _promised_save(reply) and not _save_supported(request):
        return VerifierDecision(
            DecisionKind.BLOCK,
            "unsupported_claim",
            _operator_message("unsupported_claim"),
            "",
            "I have not done that yet. Let me confirm the details first.",
        )
    return None


def _promised_transfer(reply: str) -> bool:
    """Return whether the reply promises a transfer rather than asking about one.

    Args:
        reply: The model reply text.

    Returns:
        True when a non-question sentence promises to connect or transfer the caller.
    """
    for sentence in _reply_sentences(reply):
        if sentence.endswith("?"):
            continue
        if _PROMISED_TRANSFER.search(sentence):
            return True
    return False


def _promised_save(reply: str) -> bool:
    """Return whether the reply claims a booking or saved detail.

    Args:
        reply: The model reply text.

    Returns:
        True when a non-question sentence claims a booking, save, or note.
    """
    for sentence in _reply_sentences(reply):
        if sentence.endswith("?"):
            continue
        if _PROMISED_SAVE.search(sentence):
            return True
    return False


def _transfer_started(request: VerifierRequest) -> bool:
    """Return whether a transfer was started and did not fail.

    Args:
        request: The normalized request.

    Returns:
        True when a transfer started and the outcome is not unanswered.
        A mere tool name with no started result is not enough after a failure.
    """
    if request.transfer_outcome == "unanswered":
        return False
    if request.transfer_outcome in {"started", "answered"}:
        return True
    return any(row.get("status") in {"started", "answered"} or row.get("answered") is True for row in request.tool_results)


def _transfer_answered(request: VerifierRequest) -> bool:
    """Return whether a transfer result shows the caller was connected.

    Args:
        request: The normalized request.

    Returns:
        True only when a result has answered true. A started transfer is not enough.
    """
    if request.transfer_outcome == "answered":
        return True
    return any(row.get("answered") is True for row in request.tool_results)


def _connected_claim(reply: str) -> bool:
    """Return whether the reply claims the caller is already connected.

    Args:
        reply: The model reply text.

    Returns:
        True when a non-question sentence claims a completed transfer.
    """
    for sentence in _reply_sentences(reply):
        if sentence.endswith("?"):
            continue
        if _CONNECTED_CLAIM.search(sentence):
            return True
    return False


def _required_transfer(request: VerifierRequest, reason_code: str) -> VerifierDecision:
    """Require a transfer, or a message if the last transfer was unanswered.

    Args:
        request: The normalized request.
        reason_code: The stable reason the transfer is required.

    Returns:
        Require transfer_to_human with a code-built reason and summary, or
        take_message after an unanswered transfer.
    """
    if request.transfer_outcome == "unanswered":
        return _require_message(request)
    reason, summary = _verified_transfer_fields(request)
    decision = _require("transfer_to_human", reason_code, "I'll connect you with someone who can help.")
    return replace(decision, transfer_reason=reason, transfer_summary=summary)


def _require_message(request: VerifierRequest) -> VerifierDecision:
    """Require a callback message after an unanswered transfer.

    Args:
        request: The normalized request.

    Returns:
        Require take_message. This path does not start another transfer.
    """
    reason, summary = _verified_transfer_fields(request)
    decision = _require("take_message", "transfer_unanswered", "Nobody is free to take the call. I can take a message.")
    return replace(decision, transfer_reason=reason, transfer_summary=summary)


def _verified_transfer_fields(request: VerifierRequest) -> tuple[str, str]:
    """Return a recognized reason and a summary that matches collected slots.

    Args:
        request: The normalized request, including any model transfer arguments.

    Returns:
        A reason and summary safe to hand to transfer execution. A bad model
        summary is replaced with the code-built summary.
    """
    call = request.tool_call
    proposed_reason = ""
    proposed_summary = ""
    if call is not None:
        proposed_reason = str(call.arguments.get("reason") or "").strip()
        proposed_summary = str(call.arguments.get("summary") or "").strip()
    label = request.person_label
    if not proposed_reason and label is not None and label.valid:
        proposed_reason = _label_reason_text(label.reason)
    if not proposed_reason and request.embedding_needs_person:
        proposed_reason = _label_reason_text(request.embedding_reason)
    if not proposed_summary and label is not None and label.valid:
        proposed_summary = label.summary
    reason = proposed_reason if _reason_recognized(proposed_reason) else _code_transfer_reason(request)
    summary = proposed_summary if proposed_summary and not _summary_contradicts(proposed_summary, request.slots) else _code_summary(request, reason)
    return reason, summary


def _label_reason_text(reason: str) -> str:
    """Map a label reason code to a recognized transfer reason.

    Args:
        reason: The label reason code.

    Returns:
        A recognized reason string, or the original code when it is already usable.
    """
    mapped = {
        "person": "caller asked for a person",
        "price_quote": "needs a person for price quote",
        "complaint": "needs a person for complaint",
        "billing": "needs a person for billing",
        "refund": "needs a person for refund",
        "warranty": "needs a person for warranty",
        "job_status": "needs a person for job status",
        "diagnosis": "needs a person for diagnosis",
    }
    return mapped.get(reason, reason)


def _reason_recognized(reason: str) -> bool:
    """Return whether a transfer reason is one the rules recognize.

    Args:
        reason: The model or code reason text.

    Returns:
        True when the reason matches a recognized transfer reason.
    """
    low = reason.casefold()
    if not low:
        return False
    return any(token in low for token in RECOGNIZED_TRANSFER_REASONS)


def _code_transfer_reason(request: VerifierRequest) -> str:
    """Build the transfer reason from the caller text and shared rules.

    Args:
        request: The normalized request.

    Returns:
        A recognized reason string with no extra caller detail.
    """
    heard = request.heard_text.strip()
    if heard and EmergencyGate().triggered(heard):
        return "emergency"
    control = TransferControl(_NullTransfer(), published_fee=request.published_fee)
    found = control.code_wants_transfer(heard) if heard else ""
    return found or "caller asked for a person"


def _code_summary(request: VerifierRequest, reason: str) -> str:
    """Build a transfer summary from collected slots.

    Args:
        request: The normalized request.
        reason: The verified transfer reason.

    Returns:
        A short summary. Empty slots are omitted.
    """
    parts = [reason] if reason else []
    for name in ("caller_name", "callback_phone", "street_address", "problem_summary"):
        value = str(request.slots.get(name) or "").strip()
        if value:
            parts.append(value)
    return "; ".join(parts) or "Caller asked for a person."


def _summary_contradicts(summary: str, slots: Mapping[str, str]) -> bool:
    """Return whether a model summary contradicts collected slots.

    Args:
        summary: The model-proposed summary.
        slots: Details collected from the caller.

    Returns:
        True when the summary contains a different phone number or street address.
    """
    collected_phone = _digits_only(str(slots.get("callback_phone") or ""))
    found_phones = [_digits_only(match.group(0)) for match in _PHONE.finditer(summary.replace("-", "").replace(" ", ""))]
    if collected_phone and any(phone and phone != collected_phone for phone in found_phones):
        return True
    collected_address = _folded_text(str(slots.get("street_address") or ""))
    found_address = _ADDRESS.search(summary)
    if collected_address and found_address and _folded_text(found_address.group(0)) != collected_address:
        return True
    collected_name = _folded_text(str(slots.get("caller_name") or ""))
    if collected_name and "name is" in summary.casefold() and collected_name not in _folded_text(summary):
        return True
    return False


def _save_supported(request: VerifierRequest) -> bool:
    """Return whether a tool result supports a booking or saved-detail claim.

    Args:
        request: The normalized request.

    Returns:
        True when a result shows a confirmed booking or a saved message.
    """
    for row in request.tool_results:
        if row.get("confirmed") is True or row.get("booked") is True or row.get("saved") is True:
            return True
    return False


def _reply_sentences(text: str) -> list[str]:
    """Split reply text into sentences for promise checks.

    Args:
        text: The model reply.

    Returns:
        Non-empty sentence strings.
    """
    parts: list[str] = []
    buf = ""
    for char in str(text or ""):
        buf += char
        if char in ".?!":
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return parts


def _person_signal(request: VerifierRequest) -> str:
    """Return the reason code when any person signal requires a transfer.

    Args:
        request: The normalized request.

    Returns:
        must_do_transfer, label_needs_person, embedding_needs_person, or an empty string.
    """
    if _must_do_transfer(request):
        return "must_do_transfer"
    if _label_needs_person(request):
        return "label_needs_person"
    if _embedding_needs_person(request):
        return "embedding_needs_person"
    return ""


def _embedding_needs_person(request: VerifierRequest) -> bool:
    """Return whether the sentence match may require a transfer.

    Args:
        request: The normalized request, including the label and match strength.

    Returns:
        True when the match says a person is needed. A weak match is ignored
        when a valid label says none. A strong match may still flag.
    """
    if not request.embedding_needs_person:
        return False
    label = request.person_label
    if label is not None and label.valid and label.reason == "none" and not request.embedding_strong:
        return False
    return True


def _label_needs_person(request: VerifierRequest) -> bool:
    """Return whether a valid model label says the caller needs a person.

    Args:
        request: The normalized request, including an optional person label.

    Returns:
        True only when the label is valid, the reason is not none, and known
        facts do not show an ordinary visit, settings question, or message.
        An explicit request for a person still counts. A missing or malformed
        label returns False and does not break the turn.
    """
    label = request.person_label
    if label is None or not label.valid or label.reason == "none":
        return False
    if asks_for_person(request.heard_text):
        return True
    if ordinary_turn(request.heard_text, request.published_fee):
        return False
    return True


def _must_do_transfer(request: VerifierRequest) -> bool:
    """Return whether shared transfer rules say this turn needs a person.

    Args:
        request: The normalized request, including the latest caller text.

    Returns:
        True for an emergency, a request for a person, or a human-judgment topic.
    """
    heard = request.heard_text.strip()
    if not heard:
        return False
    if EmergencyGate().triggered(heard):
        return True
    control = TransferControl(_NullTransfer(), published_fee=request.published_fee)
    return bool(control.code_wants_transfer(heard))


def _values_match(slot: str, collected: str, proposed: str) -> bool:
    """Compare a collected slot with a proposed tool argument.

    Args:
        slot: The collected slot name.
        collected: The value stored from the caller.
        proposed: The value on the tool call.

    Returns:
        True when the two values are the same after phone or text folding.
    """
    if slot in {"callback_phone", "callback_number"}:
        collected_digits = _digits_only(collected)
        return bool(collected_digits) and collected_digits == _digits_only(proposed)
    return _folded_text(collected) == _folded_text(proposed)


def _digits_only(value: str) -> str:
    """Keep only the digits in a phone value.

    Args:
        value: A phone string that may include spaces or punctuation.

    Returns:
        The digit characters, or an empty string when none are present.
    """
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _folded_text(value: str) -> str:
    """Fold text for a case-insensitive slot comparison.

    Args:
        value: A collected or proposed text value.

    Returns:
        Lowercased text with collapsed whitespace.
    """
    return " ".join(str(value or "").casefold().split())


def _argument_reason_code(reason: str) -> str:
    """Map an argument-guard reason to a stable verifier reason code.

    Args:
        reason: The short reason returned by ArgumentGuard.

    Returns:
        One of the stable argument reason codes.
    """
    text = str(reason or "")
    if "tenant" in text:
        return "tenant_from_model"
    if text.startswith("missing"):
        return "missing_argument"
    if text.startswith("unexpected"):
        return "unexpected_argument"
    if text.startswith("unknown"):
        return "unknown_tool"
    return "invalid_argument"


def _operator_message(reason_code: str) -> str:
    """Return the plain-language operator message for a reason code.

    Args:
        reason_code: The stable code on the decision.

    Returns:
        A message with no caller personal data. Unknown codes get a generic message.
    """
    return OPERATOR_MESSAGES.get(reason_code, "The tool call was checked and did not pass.")


def _allow(reason_code: str) -> VerifierDecision:
    """Build an allow decision.

    Args:
        reason_code: The stable allow code.

    Returns:
        An allow decision with the matching operator message.
    """
    return VerifierDecision(DecisionKind.ALLOW, reason_code, _operator_message(reason_code))


def _block(reason_code: str) -> VerifierDecision:
    """Build a block decision.

    Args:
        reason_code: The stable block code.

    Returns:
        A block decision with the matching operator message.
    """
    return VerifierDecision(DecisionKind.BLOCK, reason_code, _operator_message(reason_code))


def _require(action: str, reason_code: str, speak: str) -> VerifierDecision:
    """Build a require decision.

    Args:
        action: The next action code asks for, such as confirm_booking or transfer.
        reason_code: The stable reason code.
        speak: The short line that may be spoken to the caller. This is not the operator message.

    Returns:
        A require decision with the matching operator message.
    """
    return VerifierDecision(DecisionKind.REQUIRE, reason_code, _operator_message(reason_code), action, speak)


class _NullTransfer:
    """Stand-in port so TransferControl can reuse the shared must-do rules."""

    def transfer_to_human(self, reason: str, summary: str) -> dict[str, object]:
        """Ignore a transfer attempt. The verifier never starts a transfer itself.

        Args:
            reason: Unused transfer reason.
            summary: Unused transfer summary.

        Returns:
            An unanswered result. The verifier does not call this during a check.
        """
        return {"ok": True, "answered": False}

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict[str, object]:
        """Ignore a message attempt. The verifier never saves a message itself.

        Args:
            reason: Unused message reason.
            summary: Unused message summary.
            callback_number: Unused callback number.

        Returns:
            An unsaved result. The verifier does not call this during a check.
        """
        return {"ok": True, "saved": False}
