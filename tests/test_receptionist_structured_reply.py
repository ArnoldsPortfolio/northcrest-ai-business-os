"""Strict structured replies, visit intent, corrections, and booking speech."""

from __future__ import annotations

from northcrest_sales.receptionist.choice import match_offered_slot
from northcrest_sales.receptionist.extract import slots_from_speech, trade_from_text
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.intent import booking_intent
from northcrest_sales.receptionist.reported import accept_reported_facts, facts_from_reply
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.structured import SpokenFieldStream, encode_reply, parse_reply, reply_schema
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind, ProposedToolCall, VerifierRequest, caller_said_yes, decide_receptionist_tool_call
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _run, _session

OFFERED = {
    "slots": (
        {"slot_id": "slot-a", "spoken": "Tuesday at 9 AM"},
        {"slot_id": "slot-b", "spoken": "Tuesday at 1 PM"},
    )
}


def test_schema_is_strict_and_orders_label_speech_then_facts() -> None:
    schema = reply_schema()
    assert schema["additionalProperties"] is False
    assert schema["required"][0] == "person_reason"
    assert schema["required"][2] == "spoken"
    assert schema["required"][-1] == "problem_quote"
    assert "price_quote" in schema["properties"]["person_reason"]["enum"]
    assert "diagnosis" in schema["properties"]["person_reason"]["enum"]


def test_only_the_decoded_spoken_field_is_handed_to_speech() -> None:
    raw = encode_reply("I can check Tuesday.", name="Cynthia Park", name_quote="Cynthia Park")
    stream = SpokenFieldStream()
    spoken = ""
    for index in range(0, len(raw), 7):
        spoken += stream.feed(raw[index : index + 7])
    parsed = stream.finish()
    assert spoken == "I can check Tuesday."
    assert parsed.valid is True
    assert "person_reason" not in spoken
    assert parse_reply("I can check Tuesday.").valid is False


def test_plain_model_text_is_not_spoken() -> None:
    session = _session()

    class Plain:
        def stream_turn(self, request):
            from northcrest_ports.voice_cascade import LlmEvent

            yield LlmEvent(kind="text", text="Your visit is confirmed.")
            yield LlmEvent(kind="done")

    spoken = ReceptionistTurn(Plain()).run(session, "hello")
    assert spoken.text == "Sorry, I missed that. Could you say that again?"
    assert "confirmed" not in spoken.text


def test_reported_names_and_streets_from_structured_quotes() -> None:
    cases = (
        ("Sure, Cynthia Park", "Cynthia Park"),
        ("My name's Elena Petrova", "Elena Petrova"),
        ("Francis Okafor here", "Francis Okafor"),
        ("My name is Jared Williams, 7025550199", "Jared Williams"),
        ("This is Sean O'Connor", "Sean O'Connor"),
    )
    for line, name in cases:
        assert slots_from_speech(line).get("caller_name") == name
        accepted = accept_reported_facts(
            facts_from_reply({"name": name, "name_quote": name}),
            line,
        )
        assert accepted.name == name
    street = accept_reported_facts(
        facts_from_reply({"street": '"84 Lake Mead Boulevard"', "street_quote": "84 Lake Mead Boulevard"}),
        "The house is 84 Lake Mead Boulevard.",
    )
    assert street.street == "84 Lake Mead Boulevard"


def test_visit_intent_rejects_false_quote_and_callback_labels() -> None:
    assert booking_intent("This is Leonard Price.", already=True, trade_known=True).wants_booking is True
    assert booking_intent("My callback number is wrong.", already=True, trade_known=True).wants_booking is True
    assert booking_intent("Please hold off on booking.", already=True, trade_known=True).wants_booking is False
    assert booking_intent("Please cancel that visit.", already=True).wants_booking is False
    quote = accept_reported_facts(
        facts_from_reply({"visit": "quote_only", "visit_quote": "Our furnace won't ignite"}),
        "Our furnace won't ignite.",
    )
    assert quote.visit == ""
    callback = accept_reported_facts(
        facts_from_reply({"visit": "callback_only", "visit_quote": "My callback number is wrong"}),
        "My callback number is wrong.",
    )
    assert callback.visit == ""


def test_corrections_replace_name_phone_and_time_and_clear_the_old_yes() -> None:
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=FakeAvailability(),
        booking=FakeBooking(enabled=True),
        transfer_port=FakeTransfer(),
    )
    session.slots.apply(
        {
            "caller_name": "Elena Petrova",
            "callback_phone": "7025550101",
            "street_address": "18 Pine Street",
            "selected_slot_id": "slot-a",
            "appointment_time": "Tuesday at 9 AM",
            "caller_confirmed": "yes",
        }
    )
    session.last_availability = OFFERED
    session.offered_slot_ids = ("slot-a", "slot-b")
    accepted = accept_reported_facts(
        facts_from_reply(
            {
                "name": "Ramos-Diaz",
                "name_quote": "Ramos-Diaz",
                "phone": "7025550199",
                "phone_quote": "7025550199",
                "time": "Tuesday at 1 PM",
                "time_quote": "Tuesday at 1 PM",
            }
        ),
        "The name is Ramos-Diaz, the number is 7025550199, and Tuesday at 1 PM.",
        OFFERED,
    )
    session.apply_accepted_facts(accepted, "The name is Ramos-Diaz, the number is 7025550199, and Tuesday at 1 PM.")
    assert session.slots.get("caller_name") == "Ramos-Diaz"
    assert session.slots.get("callback_phone") == "7025550199"
    assert session.slots.get("selected_slot_id") == "slot-b"
    assert session.slots.get("caller_confirmed") == ""


def test_afternoon_slot_matches_when_exactly_one_offer_fits() -> None:
    choice = match_offered_slot("the afternoon slot on Tuesday", OFFERED)
    assert choice.slot_id == "slot-b"
    both = {
        "slots": (
            {"slot_id": "slot-a", "spoken": "Tuesday at 1 PM"},
            {"slot_id": "slot-b", "spoken": "Tuesday at 3 PM"},
        )
    }
    assert match_offered_slot("the afternoon slot on Tuesday", both).status == "slot_ambiguous"


def test_missed_trade_phrases_are_recognized() -> None:
    assert trade_from_text("The garbage disposal is jammed.") == "plumbing"
    assert trade_from_text("The thing that cools the air stopped.") == "hvac"
    assert trade_from_text("The shower's ice cold.") == "hvac"
    assert trade_from_text("The ceiling light is out.") == "electrical"


def test_model_transfer_is_blocked_on_a_plain_in_area_visit() -> None:
    blocked = decide_receptionist_tool_call(
        VerifierRequest(
            state=__import__("northcrest_sales.receptionist.state_machine", fromlist=["CallState"]).CallState.OFFER_TIMES,
            slots={"trade": "hvac", "street_address": "18 Pine Street"},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="Please send someone out.",
            tenant_id=TENANT,
            in_area=True,
            wants_booking=True,
            person_reason="none",
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "model asked", "summary": "visit"}),
        )
    )
    assert blocked.kind is DecisionKind.BLOCK
    allowed = decide_receptionist_tool_call(
        VerifierRequest(
            state=blocked and __import__("northcrest_sales.receptionist.state_machine", fromlist=["CallState"]).CallState.OFFER_TIMES,
            slots={"trade": "hvac"},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="I want to talk to a person.",
            tenant_id=TENANT,
            in_area=True,
            wants_booking=True,
            person_reason="none",
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "caller asked", "summary": "person"}),
        )
    )
    assert allowed.kind is DecisionKind.ALLOW


def test_confirm_is_not_a_clear_yes_and_booking_needs_one() -> None:
    assert caller_said_yes("Please confirm the street.") is False
    assert caller_said_yes("Yes, that's right.") is True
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
    _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
            "Tuesday at 9 AM works.",
            "Please confirm the details.",
        ],
        llm=PathLlm(book_without_yes=True),
    )
    assert booking.booked == []


def test_confirmation_is_spoken_by_code_only_after_a_booking() -> None:
    session = _session()
    _llm, spoken = _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
            "Tuesday at 9 AM works.",
            "Yes, that's right.",
        ],
    )
    assert spoken[-1].text.startswith("Your visit is booked for")
    claim = ReceptionistTurn(PathLlm()).run(_session(), "hello")
    assert "confirmed" not in claim.text.lower()


def test_label_and_booking_intent_share_one_reply() -> None:
    session = _session()
    session.hear("hello")
    session.hear("The AC is not cooling. I am in 89101.")

    class OneReply:
        def stream_turn(self, request):
            from northcrest_ports.voice_cascade import LlmEvent

            yield LlmEvent(
                kind="text",
                text=encode_reply(
                    "I can look up a time.",
                    person_reason="none",
                    visit="wants_visit",
                    visit_quote="come out",
                    trade="hvac",
                    trade_quote="AC",
                ),
            )
            yield LlmEvent(kind="done")

    spoken = ReceptionistTurn(OneReply()).run(session, "Please come out and look at the AC.")
    assert spoken.label_valid is True
    assert spoken.label_needs_person is False
    assert session.wants_booking is True
    assert "person_reason" not in spoken.text
    assert "I can look up a time." in spoken.text


def test_invalid_label_still_keeps_valid_facts() -> None:
    session = _session()
    session.hear("hello")

    class BadLabel:
        def stream_turn(self, request):
            from northcrest_ports.voice_cascade import LlmEvent

            yield LlmEvent(
                kind="text",
                text=encode_reply("Thanks, I have the name.", person_reason="nope", name="Riley Chen", name_quote="Riley Chen"),
            )
            yield LlmEvent(kind="done")

    spoken = ReceptionistTurn(BadLabel()).run(session, "This is Riley Chen.")
    assert spoken.label_valid is False
    assert session.slots.get("caller_name") == "Riley Chen"
    assert spoken.text == "Thanks, I have the name."
    assert session.machine.state.value != "TRANSFER"


def test_cutoff_json_speaks_only_clean_speech() -> None:
    session = _session()
    session.hear("hello")
    raw = encode_reply("We can help with that.", person_reason="none", name="Riley Chen", name_quote="Riley Chen")
    cut = raw[: raw.index("We can help") + len("We can")]

    class Cutoff:
        def stream_turn(self, request):
            from northcrest_ports.voice_cascade import LlmEvent

            yield LlmEvent(kind="text", text=cut)
            yield LlmEvent(kind="done")

    spoken = ReceptionistTurn(Cutoff()).run(session, "The heater is cold.")
    assert "person_reason" not in spoken.text
    assert "name_quote" not in spoken.text
    assert "{" not in spoken.text
    assert spoken.label_valid is False


def test_emergency_with_booking_facts_does_not_book() -> None:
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
    session.hear("hello")
    session.hear("The AC is not cooling. I want to book. I am in 89101.")
    session.slots.apply({"caller_name": "Riley Chen"})
    spoken = ReceptionistTurn(PathLlm()).run(session, "I smell gas and I still want the Tuesday visit.")
    assert spoken.code_only == "emergency"
    assert booking.booked == []
    assert session.llm_tools() == ()
    assert "person_reason" not in spoken.text
