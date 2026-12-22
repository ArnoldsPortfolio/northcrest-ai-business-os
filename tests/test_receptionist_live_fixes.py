"""Booking safety, carried facts, quotes, and reply parsing."""

from __future__ import annotations

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall
from northcrest_sales.receptionist.extract import slots_from_speech
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.reported import accept_reported_facts, facts_from_reply
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.structured import encode_reply, parse_reply
from northcrest_sales.receptionist.turn import ReceptionistTurn
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _run, _session


class ScriptLlm:
    """Returns one scripted model result per call."""

    def __init__(self, turns: list[list[LlmEvent]]) -> None:
        self.turns = list(turns)
        self.requests = []

    def stream_turn(self, request):
        self.requests.append(request)
        events = self.turns.pop(0) if self.turns else [LlmEvent(kind="text", text=encode_reply("How can I help?")), LlmEvent(kind="done")]
        yield from events


def _booking_session() -> tuple[CallSession, FakeBooking]:
    booking = FakeBooking(enabled=True)
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=FakeAvailability(),
        booking=booking,
        transfer_port=FakeTransfer(),
    )
    return session, booking


def test_yes_before_the_readback_does_not_book_a_later_slot() -> None:
    session, booking = _booking_session()
    _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
            "Go ahead and schedule the technician.",
            "Tuesday at 9 AM works.",
        ],
        llm=PathLlm(),
    )
    assert booking.booked == []
    assert session.slots.get("caller_confirmed") == ""


def test_yes_then_changed_time_needs_a_new_yes() -> None:
    session, booking = _booking_session()
    _llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
            "Tuesday at 9 AM works.",
            "Yes, that's right.",
            "Actually make it Tuesday at 1 PM.",
        ],
    )
    assert booking.booked == ["slot-a"]
    assert session.slots.get("selected_slot_id") == "slot-b"
    assert session.slots.get("caller_confirmed") == ""
    assert spoken[-1].tool_name != "book_appointment" or booking.booked == ["slot-a"]


def test_facts_in_the_reply_after_a_tool_call_are_applied() -> None:
    session = _session()
    _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Riley Chen, 7025550148, 18 Pine Street.",
        ],
    )
    assert session.offered_slot_ids
    llm = ScriptLlm(
        [
            [
                LlmEvent(
                    kind="tool_calls",
                    tool_calls=(LlmToolCall(id="a1", name="get_availability", arguments={"job_type": "hvac", "address": "18 Pine Street"}),),
                ),
                LlmEvent(kind="done"),
            ],
            [
                LlmEvent(
                    kind="text",
                    text=encode_reply(
                        "I have Tuesday at 9 AM or Tuesday at 1 PM.",
                        phone="7025550166",
                        phone_quote="7025550166",
                        time="Tuesday at 1 PM",
                        time_quote="the later one",
                    ),
                ),
                LlmEvent(kind="done"),
            ],
        ]
    )
    ReceptionistTurn(llm).run(session, "Use 7025550166, and the later one.")
    assert session.slots.get("callback_phone") == "7025550166"
    assert session.slots.get("selected_slot_id") == "slot-b"


def test_old_quote_does_not_overwrite_a_newer_correction() -> None:
    turns = ("This is Riley Chen.", "Sorry, the name is Morgan Hale.")
    old = accept_reported_facts(
        facts_from_reply({"name": "Riley Chen", "name_quote": "Riley Chen"}),
        turns[-1],
        caller_turns=turns,
    )
    session = _session()
    session.caller_turns.extend(turns)
    session.slots.apply({"caller_name": "Morgan Hale"})
    session.name_from_quote = True
    session.fact_turns["caller_name"] = 1
    session.apply_accepted_facts(old, turns[-1])
    assert session.slots.get("caller_name") == "Morgan Hale"


def test_phone_correction_is_stored_from_the_caller_quote() -> None:
    session = _session()
    session.hear("hello")
    session.slots.apply({"callback_phone": "7025550148"})
    llm = ScriptLlm(
        [
            [
                LlmEvent(
                    kind="text",
                    text=encode_reply(
                        "I updated the callback number.",
                        phone="7025550199",
                        phone_quote="7025550199",
                    ),
                ),
                LlmEvent(kind="done"),
            ]
        ]
    )
    ReceptionistTurn(llm).run(session, "My callback number is wrong, it's 7025550199.")
    assert session.slots.get("callback_phone") == "7025550199"


def test_pattern_words_are_not_stored_as_a_caller_name() -> None:
    for line in ("My AC is out.", "Our AC stopped.", "My ZIP is 89101."):
        assert "caller_name" not in slots_from_speech(line)


def test_duplicated_json_speaks_the_first_object_once() -> None:
    raw = encode_reply("We open at 8.")
    parsed = parse_reply(raw + raw)
    assert parsed.valid is True
    assert parsed.spoken == "We open at 8."
    session = _session()
    session.hear("hello")
    llm = ScriptLlm([[LlmEvent(kind="text", text=raw + raw), LlmEvent(kind="done")]])
    spoken = ReceptionistTurn(llm).run(session, "The heater is making a noise.")
    assert spoken.text == "We open at 8."
    assert spoken.text.count("We open at 8.") == 1


def test_unclear_yes_is_reasked_once_and_does_not_book() -> None:
    session, booking = _booking_session()
    _llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
            "Tuesday at 9 AM works.",
            "I guess so, possibly.",
        ],
    )
    assert booking.booked == []
    assert "yes" in spoken[-1].text.lower()


def test_price_quote_label_wins_over_booking() -> None:
    session = _session()
    session.hear("hello")
    llm = ScriptLlm(
        [
            [
                LlmEvent(
                    kind="text",
                    text=encode_reply(
                        "I can have someone call you.",
                        person_reason="price_quote",
                        person_summary="asks the price to replace the system",
                        visit="wants_visit",
                        visit_quote="replace the system",
                    ),
                ),
                LlmEvent(kind="done"),
            ]
        ]
    )
    spoken = ReceptionistTurn(llm).run(session, "How much to replace the system? Please schedule someone.")
    assert spoken.code_only == "transfer"
    assert spoken.tool_name != "book_appointment"
    assert session.machine.state.value == "TRANSFER"


def test_address_form_does_not_block_availability() -> None:
    from northcrest_sales.receptionist.availability import fill_availability_arguments

    filled = fill_availability_arguments(
        trade="hvac",
        street_address="44 Pebble Way",
        job_type="AC",
        address="44 Pebble Way, Las Vegas, NV",
    )
    assert filled.allowed is True
    road = fill_availability_arguments(
        trade="hvac",
        street_address="44 Pebble Road",
        job_type="hvac",
        address="44 Pebble Rd",
    )
    assert road.allowed is True


def test_blocked_visit_transfer_is_not_a_tool_failure() -> None:
    session = _session()
    session.hear("hello")
    session.in_area = True
    session.wants_booking = True
    llm = ScriptLlm(
        [
            [
                LlmEvent(
                    kind="tool_calls",
                    tool_calls=(LlmToolCall(id="t1", name="transfer_to_human", arguments={"reason": "model asked", "summary": "wants a visit"}),),
                ),
                LlmEvent(kind="done"),
            ],
            [LlmEvent(kind="text", text=encode_reply("I can look up a time.")), LlmEvent(kind="done")],
        ]
    )
    ReceptionistTurn(llm).run(session, "Please send a technician this afternoon.")
    assert session.transfer.tool_failures == 0
