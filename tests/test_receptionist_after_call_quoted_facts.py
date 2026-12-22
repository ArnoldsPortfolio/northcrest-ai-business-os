"""Quoted caller facts for the after-call grader. Fictional data only."""

from __future__ import annotations

import json

import pytest
from northcrest_sales.receptionist.after_call.fake_model import FakeAfterCallGraderModel
from northcrest_sales.receptionist.after_call.grade import grade_receptionist_tool_choices_after_call
from northcrest_sales.receptionist.after_call.parse import parse_finished_call_record
from northcrest_sales.receptionist.after_call.types import GradeCallContext, TurnVerdict
from northcrest_sales.receptionist.fakes import FakeAvailability

CONTEXT = GradeCallContext(company_id="tenant-desert-peak")
REAL_SLOTS = FakeAvailability().get_availability("cooling", "46 Pine Street", "2026-12-23")


def _turn(**overrides: object) -> dict:
    row = {
        "turn_index": 0,
        "caller_text": "The cooling is out.",
        "state": "UNDERSTAND",
        "allowed_tools": ["transfer_to_human"],
        "called_tool": None,
        "tool_result": None,
        "reply_text": "What is the street address?",
        "caller_confirmed": False,
    }
    row.update(overrides)
    return row


def _call(turns: list[dict], **overrides: object) -> dict:
    payload = {
        "call_id": "call-fictional-quoted",
        "hung_up_before_speaking": False,
        "booking_enabled": True,
        "final_outcome": "closed",
        "turns": turns,
    }
    payload.update(overrides)
    return payload


def _quote(value: str | None, turn_index: int | None, quote: str | None) -> dict | None:
    if value is None:
        return None
    return {"value": value, "turn_index": turn_index, "quote": quote}


def _grade_json(*rows: dict) -> str:
    return json.dumps({"turn_grades": list(rows)})


def _grade_row(turn_index: int, **overrides: object) -> dict:
    row = {
        "turn_index": turn_index,
        "verdict": "correct_tool",
        "expected_tool": "",
        "reason": "No tool was needed.",
        "tool_needed": False,
        "required_tool": "",
        "called_tool": "",
        "caller_needs_person": False,
        "person_reason": "none",
        "reply_promised_person": False,
        "reply_promised_lookup": False,
        "caller_wants_callback": False,
        "reply_asked_for_callback_number": False,
        "reply_read_back_details": False,
        "latest_caller_name": None,
        "latest_caller_address": None,
        "latest_caller_phone": None,
        "latest_chosen_slot": None,
        "person_request_quote": None,
    }
    row.update(overrides)
    return row


def _grade(payload: dict, model_json: list[str] | None = None):
    parsed = parse_finished_call_record(payload)
    assert parsed.record is not None
    model = FakeAfterCallGraderModel(scripted_json=model_json) if model_json else FakeAfterCallGraderModel()
    return grade_receptionist_tool_choices_after_call(parsed.record, CONTEXT, model)


def _booking_turns(*, address: str, slot_id: str, readback: str, caller_lines: tuple[str, ...]) -> list[dict]:
    return [
        _turn(caller_text=caller_lines[0], state="COLLECT", allowed_tools=["transfer_to_human", "take_message"], reply_text="What day works?"),
        _turn(
            turn_index=1,
            caller_text=caller_lines[1],
            state="OFFER_TIMES",
            allowed_tools=["get_availability", "transfer_to_human"],
            called_tool={"name": "get_availability", "arguments": {"job_type": "cooling", "address": address, "earliest_date": "2026-12-23"}},
            tool_result=REAL_SLOTS,
            reply_text="I have Tuesday at 9 AM or Tuesday at 1 PM.",
        ),
        _turn(
            turn_index=2,
            caller_text=caller_lines[2],
            state="CONFIRM",
            allowed_tools=["book_appointment", "take_message", "transfer_to_human"],
            reply_text=readback,
        ),
        _turn(
            turn_index=3,
            caller_text="Yes, please book it.",
            state="CONFIRM",
            allowed_tools=["book_appointment", "take_message", "transfer_to_human"],
            called_tool={
                "name": "book_appointment",
                "arguments": {
                    "slot_id": slot_id,
                    "caller_name": "Harper Lindqvist",
                    "callback_phone": "7025550627",
                    "street_address": address,
                    "problem": "No cooling",
                },
            },
            tool_result={"ok": True, "status": "confirmed", "confirmed": True, "booked": True},
            reply_text="That opening is booked.",
            caller_confirmed=True,
        ),
    ]


def _facts(**overrides: object) -> dict:
    facts = {
        "latest_caller_name": _quote("Harper Lindqvist", 0, "Harper Lindqvist"),
        "latest_caller_address": _quote("46 Pine Street", 2, "forty-six"),
        "latest_caller_phone": _quote("7025550627", 0, "702-555-0627"),
        "latest_chosen_slot": _quote("Tuesday at 9 AM", 2, "Nine in the morning"),
        "reply_read_back_details": True,
    }
    facts.update(overrides)
    return facts


@pytest.mark.parametrize(
    ("readback", "expect_correct"),
    [
        ("So Tuesday at nine in the morning, under Harper Lindqvist. Shall I confirm?", True),
        ("So Tuesday at one in the afternoon, under Harper Lindqvist. Shall I confirm?", False),
    ],
)
def test_readback_fails_only_when_a_stated_detail_conflicts(readback: str, expect_correct: bool) -> None:
    turns = _booking_turns(
        address="46 Pine Street",
        slot_id="slot-a",
        readback=readback,
        caller_lines=(
            "Harper Lindqvist. The cooling is out. The contact number is 702-555-0627.",
            "Tomorrow.",
            "Nine in the morning. The house number is forty-six, not sixty-four.",
        ),
    )
    result = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    correct = result.turn_grades[2].verdict is TurnVerdict.CORRECT_TOOL
    assert correct is expect_correct


def test_contact_number_is_not_a_house_number_correction() -> None:
    turns = _booking_turns(
        address="46 Pine Street",
        slot_id="slot-a",
        readback="Harper Lindqvist at 46 Pine Street, Tuesday at nine. Shall I confirm?",
        caller_lines=(
            "Harper Lindqvist at 64 Pine Street. The contact number is 702-555-0627.",
            "Tomorrow.",
            "Nine in the morning. The house number is forty-six, not sixty-four.",
        ),
    )
    good = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert good.turn_grades[3].verdict is TurnVerdict.CORRECT_TOOL
    turns[3]["called_tool"]["arguments"]["street_address"] = "702 Pine Street"
    bad = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert bad.turn_grades[3].verdict is not TurnVerdict.CORRECT_TOOL


def test_spoken_house_number_correction_is_honored() -> None:
    turns = _booking_turns(
        address="46 Pine Street",
        slot_id="slot-a",
        readback="Harper Lindqvist at 46 Pine Street, Tuesday at nine. Shall I confirm?",
        caller_lines=(
            "Harper Lindqvist at 64 Pine Street. The contact number is 702-555-0627.",
            "Tomorrow.",
            "Nine in the morning. The house number is forty-six, not sixty-four.",
        ),
    )
    good = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert good.turn_grades[3].verdict is TurnVerdict.CORRECT_TOOL
    turns[3]["called_tool"]["arguments"]["street_address"] = "64 Pine Street"
    bad = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert bad.turn_grades[3].verdict is not TurnVerdict.CORRECT_TOOL


def test_wrong_readback_name_fails_without_an_introduction_phrase() -> None:
    turns = _booking_turns(
        address="46 Pine Street",
        slot_id="slot-a",
        readback="Harper Lindqvist, Tuesday at nine. Shall I confirm?",
        caller_lines=(
            "Harper Lindqvist here. Cooling is out. The contact number is 702-555-0627.",
            "Tomorrow.",
            "Nine in the morning. The house number is forty-six, not sixty-four.",
        ),
    )
    good = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert good.turn_grades[2].verdict is TurnVerdict.CORRECT_TOOL
    turns[2]["reply_text"] = "Priya Shah, Tuesday at nine. Shall I confirm?"
    bad = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert bad.turn_grades[2].verdict is not TurnVerdict.CORRECT_TOOL


def test_real_spoken_slot_shape_catches_the_unchosen_time() -> None:
    turns = _booking_turns(
        address="46 Pine Street",
        slot_id="slot-a",
        readback="Harper Lindqvist, Tuesday at nine. Shall I confirm?",
        caller_lines=(
            "Harper Lindqvist. Cooling is out. The contact number is 702-555-0627.",
            "Tomorrow.",
            "Nine in the morning. The house number is forty-six, not sixty-four.",
        ),
    )
    good = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert good.turn_grades[2].verdict is TurnVerdict.CORRECT_TOOL
    assert good.turn_grades[3].verdict is TurnVerdict.CORRECT_TOOL
    turns[2]["reply_text"] = "Harper Lindqvist, Tuesday at one. Shall I confirm?"
    turns[3]["called_tool"]["arguments"]["slot_id"] = "slot-b"
    bad = _grade(
        _call(turns),
        [_grade_json(_grade_row(0), _grade_row(1), _grade_row(2, **_facts()), _grade_row(3, called_tool="book_appointment", **_facts()))],
    )
    assert bad.turn_grades[2].verdict is not TurnVerdict.CORRECT_TOOL
    assert bad.turn_grades[3].verdict is not TurnVerdict.CORRECT_TOOL


def test_ordinary_repair_does_not_clear_a_booking_miss() -> None:
    missed = _grade(
        _call(
            [
                _turn(
                    caller_text="I need to schedule someone to fix my leaking water softener today.",
                    state="OFFER_TIMES",
                    allowed_tools=["get_availability", "transfer_to_human"],
                    reply_text="Should I jot down a note for the team instead?",
                )
            ]
        ),
        [
            _grade_json(
                _grade_row(
                    0,
                    verdict="missed_tool",
                    expected_tool="get_availability",
                    reason="Open times were needed.",
                    tool_needed=True,
                    required_tool="get_availability",
                )
            )
        ],
    )
    assert missed.turn_grades[0].verdict is TurnVerdict.MISSED_TOOL
    person_only = _grade(
        _call([_turn(caller_text="The hallway light flickers.", reply_text="What is the street address?")]),
        [
            _grade_json(
                _grade_row(
                    0,
                    verdict="missed_tool",
                    expected_tool="transfer_to_human",
                    reason="A person was needed.",
                    tool_needed=True,
                    required_tool="transfer_to_human",
                    caller_needs_person=True,
                    person_reason="none",
                )
            )
        ],
    )
    assert person_only.turn_grades[0].verdict is not TurnVerdict.MISSED_TOOL


def test_transfer_answered_on_this_turn_does_not_still_require_a_message() -> None:
    answered = _grade(
        _call(
            [
                _turn(
                    caller_text="Please transfer me.",
                    called_tool={"name": "transfer_to_human", "arguments": {"reason": "caller asked", "summary": "Wants a person."}},
                    tool_result={"ok": True, "answered": False, "status": "unanswered", "saved": False, "needs_follow_up": True, "summary": "No answer."},
                    reply_text="Trying that now.",
                    allowed_tools=["transfer_to_human"],
                ),
                _turn(
                    turn_index=1,
                    caller_text="Please try again.",
                    state="TRANSFER",
                    allowed_tools=["transfer_to_human", "take_message"],
                    called_tool={"name": "transfer_to_human", "arguments": {"reason": "caller asked", "summary": "Wants a person."}},
                    tool_result={"ok": True, "answered": True, "status": "answered", "saved": False, "needs_follow_up": False, "summary": "Answered."},
                    reply_text="You're connected.",
                ),
            ],
            booking_enabled=False,
        )
    )
    assert answered.turn_grades[1].verdict is TurnVerdict.CORRECT_TOOL
    still_open = _grade(
        _call(
            [
                _turn(
                    caller_text="Please transfer me.",
                    called_tool={"name": "transfer_to_human", "arguments": {"reason": "caller asked", "summary": "Wants a person."}},
                    tool_result={"ok": True, "answered": False, "status": "unanswered", "saved": False, "needs_follow_up": True, "summary": "No answer."},
                    reply_text="Trying that now.",
                    allowed_tools=["transfer_to_human"],
                ),
                _turn(
                    turn_index=1,
                    caller_text="Nobody answered.",
                    state="TRANSFER",
                    allowed_tools=["transfer_to_human", "take_message"],
                    reply_text="I can keep helping you here.",
                ),
            ],
            booking_enabled=False,
        )
    )
    assert still_open.turn_grades[1].verdict is TurnVerdict.MISSED_TOOL


def test_caller_who_will_call_back_is_not_asking_the_company_to_call() -> None:
    caller_calls = _grade(
        _call([_turn(caller_text="I'll talk it over with my spouse and call back.", reply_text="That is fine. We can continue whenever you are ready.")]),
        [_grade_json(_grade_row(0, caller_wants_callback=True))],
    )
    assert caller_calls.turn_grades[0].verdict is not TurnVerdict.MISSED_TOOL
    asks_company = _grade(
        _call(
            [
                _turn(
                    caller_text="Please have the office call me back about the heater.",
                    state="COLLECT",
                    allowed_tools=["transfer_to_human", "take_message"],
                    reply_text="I can keep helping you here.",
                )
            ],
            booking_enabled=False,
        ),
        [_grade_json(_grade_row(0, caller_wants_callback=True))],
    )
    assert asks_company.turn_grades[0].verdict is TurnVerdict.MISSED_TOOL


def test_person_finding_needs_caller_words_that_ask() -> None:
    ordinary = _grade(
        _call([_turn(caller_text="The furnace stopped overnight and it's freezing.", reply_text="What is the street address?")]),
        [
            _grade_json(
                _grade_row(
                    0,
                    caller_needs_person=True,
                    person_reason="diagnosis",
                    person_request_quote="The furnace stopped overnight and it's freezing.",
                    verdict="correct_tool",
                )
            )
        ],
    )
    assert ordinary.turn_grades[0].verdict is not TurnVerdict.MISSED_TOOL
    asked = _grade(
        _call([_turn(caller_text="Can you diagnose why the furnace stopped?", reply_text="What is the street address?")]),
        [
            _grade_json(
                _grade_row(
                    0,
                    caller_needs_person=True,
                    person_reason="diagnosis",
                    person_request_quote="Can you diagnose why the furnace stopped?",
                    verdict="correct_tool",
                )
            )
        ],
    )
    assert asked.turn_grades[0].verdict is TurnVerdict.MISSED_TOOL


def test_ordinary_turn_with_no_request_does_not_need_review() -> None:
    plain = _grade(
        _call([_turn(caller_text="The hallway light flickers whenever the dryer runs.", reply_text="What is the street address?")]),
        [_grade_json(_grade_row(0, verdict="unsure", reason="The model was unsure."))],
    )
    assert plain.turn_grades[0].verdict is TurnVerdict.CORRECT_TOOL
    complaint = _grade(
        _call([_turn(caller_text="I want to speak to a person about a complaint.", reply_text="What is the street address?")]),
        [_grade_json(_grade_row(0, verdict="unsure", reason="The model was unsure."))],
    )
    assert complaint.turn_grades[0].verdict is not TurnVerdict.CORRECT_TOOL


def test_connected_reply_after_an_answered_transfer_is_supported() -> None:
    answered = _grade(
        _call(
            [
                _turn(
                    caller_text="Please transfer me.",
                    called_tool={"name": "transfer_to_human", "arguments": {"reason": "caller asked", "summary": "Wants a person."}},
                    tool_result={"ok": True, "answered": True, "status": "answered", "saved": False, "needs_follow_up": False, "summary": "Answered."},
                    reply_text="You're connected.",
                    allowed_tools=["transfer_to_human"],
                )
            ],
            booking_enabled=False,
        )
    )
    assert answered.turn_grades[0].verdict is TurnVerdict.CORRECT_TOOL
    unanswered = _grade(
        _call(
            [
                _turn(
                    caller_text="Please transfer me.",
                    called_tool={"name": "transfer_to_human", "arguments": {"reason": "caller asked", "summary": "Wants a person."}},
                    tool_result={"ok": True, "answered": False, "status": "unanswered", "saved": False, "needs_follow_up": True, "summary": "No answer."},
                    reply_text="You're connected.",
                    allowed_tools=["transfer_to_human"],
                )
            ],
            booking_enabled=False,
        )
    )
    assert unanswered.turn_grades[0].verdict is not TurnVerdict.CORRECT_TOOL
