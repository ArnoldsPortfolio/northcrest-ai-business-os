"""Deterministic tool-call verifier. Reuses the state, argument, and transfer rules."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from enum import Enum
from typing import Mapping

from northcrest_sales.receptionist.guards import ArgumentGuard, EmergencyGate, ToolPermission
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.tools import ALL_TOOLS, BOOKING_TOOLS
from northcrest_sales.receptionist.transfer import MAX_TOOL_FAILURES, TransferControl

MAX_BLOCK_TURNS = 1

_YES = re.compile(
    r"\b(yes|yeah|yep|that's right|that is right|that is correct|that's correct|please book|go ahead|confirm)\b",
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
    "unoffered_slot": "The booking slot was not offered on this call.",
    "booking_unconfirmed": "The caller has not confirmed the booking.",
    "repeated_failures": "The tool check failed again, so the next action is a transfer.",
    "invalid_request": "The verifier request is incomplete, so the tool call is blocked.",
    "promised_transfer": "The reply promised a transfer that no tool call supports, so the next action is a transfer.",
    "unsupported_claim": "The reply claimed a booking or saved detail that no tool result supports.",
    "contradictory_confirmation": "The caller both refused and accepted, so one clear confirmation is required.",
    "second_booking_same_turn": "A booking was already requested on this turn, so a second booking is blocked.",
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


@dataclass(frozen=True)
class VerifierDecision:
    """Typed outcome. The operator message is logged and is not spoken to the caller."""

    kind: DecisionKind
    reason_code: str = ""
    message: str = ""
    action: str = ""
    speak: str = ""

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
    if _must_do_transfer(request):
        return _require("transfer_to_human", "must_do_transfer", "I'll connect you with someone who can help.")
    if call.name == "book_appointment" and "book_appointment" in request.tools_called:
        return _block("second_booking_same_turn")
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
    if _must_do_transfer(request):
        return _require("transfer_to_human", "must_do_transfer", "I'll connect you with someone who can help.")
    promised = _check_reply_promises(request)
    if promised is not None:
        return promised
    return _allow("no_tool")


def _decide_transfer(request: VerifierRequest) -> VerifierDecision:
    """Allow a valid transfer. Never block one that the state and schema accept.

    Args:
        request: The normalized request whose tool call is transfer_to_human.

    Returns:
        Allow when the transfer is valid. Otherwise block with the matching reason.
    """
    call = request.tool_call
    if call is None:
        return _block("invalid_request")
    permission = ToolPermission().check(request.state, call.name)
    if not permission.allowed:
        return _block("tool_not_allowed_in_state")
    arguments_ok = ArgumentGuard().check(call.name, dict(call.arguments))
    if not arguments_ok.allowed:
        return _block(_argument_reason_code(arguments_ok.reason))
    return _allow("valid_transfer")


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
    if request.tool_failures + 1 >= MAX_TOOL_FAILURES or request.block_turns >= MAX_BLOCK_TURNS:
        return _require("transfer_to_human", "repeated_failures", "I'll connect you with someone who can help.")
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
    if _promised_transfer(reply) and not _transfer_supported(request):
        return _require("transfer_to_human", "promised_transfer", "I'll connect you with someone who can help.")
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


def _transfer_supported(request: VerifierRequest) -> bool:
    """Return whether a transfer tool call or result supports the reply.

    Args:
        request: The normalized request.

    Returns:
        True when transfer_to_human was called or a result shows the transfer.
    """
    if request.tool_call is not None and request.tool_call.name == "transfer_to_human":
        return True
    if "transfer_to_human" in request.tools_called:
        return True
    return any(bool(row.get("answered") is True or row.get("status") == "answered") for row in request.tool_results)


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
