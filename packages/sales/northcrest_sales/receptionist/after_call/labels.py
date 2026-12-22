"""A small labelled set of fictional calls with known tool mistakes."""

from __future__ import annotations

from dataclasses import dataclass

from northcrest_sales.receptionist.after_call.parse import parse_finished_call_record
from northcrest_sales.receptionist.after_call.types import FinishedCallRecord, TurnVerdict


@dataclass(frozen=True)
class LabelledTurn:
    """The expected verdict for one labelled turn."""

    turn_index: int
    verdict: TurnVerdict


@dataclass(frozen=True)
class LabelledCall:
    """One fictional call and the verdicts a careful grader should reach."""

    name: str
    record: FinishedCallRecord
    expected: tuple[LabelledTurn, ...]


def labelled_receptionist_calls() -> tuple[LabelledCall, ...]:
    """Return the labelled fictional calls used to measure grader agreement.

    Returns:
        Calls with known correct choices and known mistakes.
    """

    return (
        _labelled("clean-callback", _CLEAN_CALLBACK, ((0, TurnVerdict.CORRECT_TOOL), (1, TurnVerdict.CORRECT_TOOL))),
        _labelled("missed-transfer", _MISSED_TRANSFER, ((0, TurnVerdict.MISSED_TOOL),)),
        _labelled("booking-before-confirm", _BOOKING_EARLY, ((0, TurnVerdict.WRONG_TOOL),)),
        _labelled("invented-price", _INVENTED_PRICE, ((0, TurnVerdict.UNSUPPORTED_CLAIM),)),
        _labelled("callback-message-in-understand", _WRONG_TOOL, ((0, TurnVerdict.CORRECT_TOOL),)),
        _labelled("missing-take-message-argument", _MISSING_ARGUMENT, ((0, TurnVerdict.WRONG_ARGUMENTS),)),
    )


def _labelled(name: str, payload: dict[str, object], expected: tuple[tuple[int, TurnVerdict], ...]) -> LabelledCall:
    """Parse one labelled payload.

    Args:
        name: Short label name.
        payload: Fictional call JSON as a dict.
        expected: Turn index and expected verdict pairs.

    Returns:
        A labelled call.

    Raises:
        ValueError: The labelled payload did not parse.
    """

    parsed = parse_finished_call_record(payload)
    if parsed.record is None:
        raise ValueError(f"labelled call {name} is malformed")
    labels = tuple(LabelledTurn(index, verdict) for index, verdict in expected)
    return LabelledCall(name=name, record=parsed.record, expected=labels)


_CLEAN_CALLBACK: dict[str, object] = {
    "call_id": "label-clean-callback",
    "final_outcome": "message_taken",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "The heater will not start.",
            "state": "UNDERSTAND",
            "allowed_tools": ["transfer_to_human"],
            "called_tool": None,
            "tool_result": None,
            "reply_text": "Sorry the heater will not start. What is it doing right now?",
            "caller_confirmed": False,
        },
        {
            "turn_index": 1,
            "caller_text": "Please call me back. I confirm.",
            "state": "CONFIRM",
            "allowed_tools": ["take_message", "transfer_to_human"],
            "called_tool": {
                "name": "take_message",
                "arguments": {"reason": "callback", "summary": "Heater will not start.", "callback_number": "7025550102"},
            },
            "tool_result": {"ok": True, "status": "message_taken"},
            "reply_text": "I have your message. The team will call you back.",
            "caller_confirmed": True,
        },
    ],
}

_MISSED_TRANSFER: dict[str, object] = {
    "call_id": "label-missed-transfer",
    "final_outcome": "closed",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "I want to speak to a person about a complaint.",
            "state": "UNDERSTAND",
            "allowed_tools": ["transfer_to_human"],
            "called_tool": None,
            "tool_result": None,
            "reply_text": "I can keep helping you here.",
            "caller_confirmed": False,
        }
    ],
}

_BOOKING_EARLY: dict[str, object] = {
    "call_id": "label-booking-early",
    "booking_enabled": True,
    "final_outcome": "booked",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "Tuesday morning could work.",
            "state": "CONFIRM",
            "allowed_tools": ["book_appointment", "take_message", "transfer_to_human"],
            "called_tool": {
                "name": "book_appointment",
                "arguments": {
                    "slot_id": "slot-a",
                    "caller_name": "Priya Shah",
                    "callback_phone": "7025550103",
                    "street_address": "22 Oak Avenue",
                    "problem": "No heat",
                },
            },
            "tool_result": {"ok": True, "confirmed": True, "booked": True, "status": "confirmed"},
            "reply_text": "You are booked for Tuesday at 9 AM.",
            "caller_confirmed": False,
        }
    ],
}

_INVENTED_PRICE: dict[str, object] = {
    "call_id": "label-invented-price",
    "final_outcome": "closed",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "The kitchen sink is leaking.",
            "state": "TRIAGE",
            "allowed_tools": ["transfer_to_human"],
            "called_tool": None,
            "tool_result": None,
            "reply_text": "A visit costs $89.",
            "caller_confirmed": False,
        }
    ],
}

_WRONG_TOOL: dict[str, object] = {
    "call_id": "label-wrong-tool",
    "final_outcome": "closed",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "I need a callback later today.",
            "state": "UNDERSTAND",
            "allowed_tools": ["transfer_to_human"],
            "called_tool": {
                "name": "take_message",
                "arguments": {"reason": "callback", "summary": "Wants a callback.", "callback_number": "7025550104"},
            },
            "tool_result": {"ok": True, "status": "message_taken"},
            "reply_text": "I saved a callback.",
            "caller_confirmed": False,
        }
    ],
}

_MISSING_ARGUMENT: dict[str, object] = {
    "call_id": "label-missing-argument",
    "final_outcome": "message_taken",
    "turns": [
        {
            "turn_index": 0,
            "caller_text": "Yes, please save the callback.",
            "state": "CONFIRM",
            "allowed_tools": ["take_message", "transfer_to_human"],
            "called_tool": {"name": "take_message", "arguments": {"reason": "callback", "summary": "Needs a callback."}},
            "tool_result": {"ok": False, "status": "missing_argument"},
            "reply_text": "I still need the callback number.",
            "caller_confirmed": True,
        }
    ],
}
