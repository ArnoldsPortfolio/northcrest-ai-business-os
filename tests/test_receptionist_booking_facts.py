"""Structured caller facts, booking fill, sticky intent, and time matching."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.booking import fill_booking_arguments
from northcrest_sales.receptionist.choice import match_offered_slot
from northcrest_sales.receptionist.extract import slots_from_speech, trade_from_text, trades_from_text
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.intent import booking_intent
from northcrest_sales.receptionist.reported import accept_reported_facts, split_spoken_and_facts
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind, ProposedToolCall, VerifierRequest, decide_receptionist_tool_call
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _run, _session, _tools_offered

OFFERED = {
    "slots": (
        {"slot_id": "slot-a", "spoken": "Tuesday at 9 AM"},
        {"slot_id": "slot-b", "spoken": "Tuesday at 1 PM"},
    )
}
BOOK_SLOTS = {
    "caller_name": "Mira Chen",
    "callback_phone": "7025550166",
    "street_address": "44 Willow Road",
    "problem_summary": "The heat pump will not start.",
    "trade": "hvac",
    "selected_slot_id": "slot-a",
    "caller_confirmed": "yes",
}


class FactsLlm:
    """Returns a FACTS line, then the booking tool the state offers."""

    def __init__(self, facts_line: str, *, book_args: dict | None = None) -> None:
        self.facts_line = facts_line
        self.book_args = book_args or {}
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        names = {tool.name for tool in request.tools}
        last = request.messages[-1].content.lower() if request.messages else ""
        if request.tool_results:
            yield LlmEvent(kind="text", text=_facts_reply(request, self.facts_line, "Thanks, I have that."))
            yield LlmEvent(kind="done")
            return
        if "get_availability" in names:
            yield LlmEvent(kind="text", text=_facts_reply(request, self.facts_line, ""))
            yield LlmEvent(
                kind="tool_calls",
                tool_calls=(
                    LlmToolCall(
                        id="avail_facts",
                        name="get_availability",
                        arguments={"job_type": "heat pump will not start", "address": "44 Willow Road, 89101", "earliest_date": "2026-12-22"},
                    ),
                ),
            )
            yield LlmEvent(kind="done")
            return
        if "book_appointment" in names and "yes" in last:
            args = {
                "slot_id": "slot-a",
                "caller_name": "Mira Chen",
                "callback_phone": "7025550166",
                "street_address": "44 Willow Road, 89101",
                "problem": "the outdoor unit never kicked on",
            }
            args.update(self.book_args)
            yield LlmEvent(kind="tool_calls", tool_calls=(LlmToolCall(id="book_facts", name="book_appointment", arguments=args),))
            yield LlmEvent(kind="done")
            return
        yield LlmEvent(kind="text", text=_facts_reply(request, self.facts_line, "What should I check next?"))
        yield LlmEvent(kind="done")


def _facts_reply(request: LlmTurnRequest, facts_line: str, spoken: str) -> str:
    from northcrest_sales.receptionist.structured import encode_reply

    fields = {}
    keys = (
        "name_quote",
        "trade_quote",
        "visit_quote",
        "time_quote",
        "street_quote",
        "zip_quote",
        "problem_quote",
        "name",
        "trade",
        "visit",
        "time",
        "street",
        "zip",
        "problem",
    )
    text = facts_line.replace("FACTS", "").strip()
    positions = sorted((text.find(f"{key}="), key) for key in keys if f"{key}=" in text)
    for index, (start, key) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else len(text)
        fields[key] = text[start + len(key) + 1 : end].strip()
    visit = {"yes": "wants_visit", "refuse": "refuses", "callback": "callback_only", "quote": "quote_only"}.get(
        fields.get("visit", ""), fields.get("visit", "none")
    )
    return encode_reply(
        spoken or "Thanks.",
        visit=visit or "none",
        visit_quote=fields.get("visit_quote", ""),
        name=fields.get("name", ""),
        name_quote=fields.get("name_quote", ""),
        trade=fields.get("trade", ""),
        trade_quote=fields.get("trade_quote", ""),
        problem=fields.get("problem", ""),
        problem_quote=fields.get("problem_quote", ""),
    )


def _book_request(*, arguments: dict, slots: dict | None = None, confirmed: bool = True, heard: str = "Yes, that's right.") -> VerifierRequest:
    return VerifierRequest(
        state=CallState.CONFIRM,
        slots=slots or BOOK_SLOTS,
        caller_confirmed=confirmed,
        offered_slot_ids=("slot-a", "slot-b"),
        booking_enabled=True,
        tool_failures=0,
        block_turns=0,
        heard_text=heard,
        tenant_id=TENANT,
        tool_call=ProposedToolCall("book_appointment", arguments),
    )


def test_booking_fills_session_details_when_the_model_adds_a_zip_or_rewords() -> None:
    arguments = {
        "slot_id": "slot-a",
        "caller_name": "Mira Chen",
        "callback_phone": "7025550166",
        "street_address": "44 Willow Road, 89101",
        "problem": "the outdoor unit never kicked on",
    }
    decision = decide_receptionist_tool_call(_book_request(arguments=arguments))
    assert decision.kind is DecisionKind.ALLOW
    filled = fill_booking_arguments(
        caller_name="Mira Chen",
        callback_phone="7025550166",
        street_address="44 Willow Road",
        problem="The heat pump will not start.",
        trade="hvac",
        proposed_name="Mira Chen",
        proposed_phone="7025550166",
        proposed_address="44 Willow Road, 89101",
        proposed_problem="the outdoor unit never kicked on",
    )
    assert filled.allowed is True
    assert filled.street_address == "44 Willow Road"
    assert filled.problem == "The heat pump will not start."


def test_booking_still_blocks_a_different_street_or_an_unoffered_slot() -> None:
    wrong_street = decide_receptionist_tool_call(
        _book_request(
            arguments={
                "slot_id": "slot-a",
                "caller_name": "Mira Chen",
                "callback_phone": "7025550166",
                "street_address": "9 Cedar Court",
                "problem": "The heat pump will not start.",
            }
        )
    )
    assert wrong_street.kind is DecisionKind.REQUIRE
    assert wrong_street.reason_code == "slot_mismatch"
    unoffered = decide_receptionist_tool_call(
        _book_request(
            arguments={
                "slot_id": "slot-z",
                "caller_name": "Mira Chen",
                "callback_phone": "7025550166",
                "street_address": "44 Willow Road",
                "problem": "The heat pump will not start.",
            }
        )
    )
    assert unoffered.reason_code == "unoffered_slot"
    maybe = decide_receptionist_tool_call(
        _book_request(
            arguments={
                "slot_id": "slot-a",
                "caller_name": "Mira Chen",
                "callback_phone": "7025550166",
                "street_address": "44 Willow Road",
                "problem": "The heat pump will not start.",
            },
            confirmed=False,
            heard="Maybe later.",
        )
    )
    assert maybe.reason_code == "booking_unconfirmed"


def test_booking_format_block_does_not_transfer() -> None:
    decision = decide_receptionist_tool_call(
        _book_request(
            arguments={
                "slot_id": "slot-a",
                "caller_name": "Mira Chen",
                "callback_phone": "7025550166",
                "street_address": "9 Cedar Court",
                "problem": "The heat pump will not start.",
            }
        )
    )
    assert decision.action != "transfer_to_human"


@pytest.mark.parametrize(
    ("line", "facts_line", "name"),
    [
        (
            "Mira Chen speaking, the heat pump will not start.",
            "FACTS name=Mira Chen name_quote=Mira Chen speaking trade=hvac trade_quote=heat pump",
            "Mira Chen",
        ),
        (
            "You've reached Omar Haddad at the Willow house.",
            "FACTS name=Omar Haddad name_quote=Omar Haddad",
            "Omar Haddad",
        ),
        (
            "Priya Shah here, calling about the furnace.",
            "FACTS name=Priya Shah name_quote=Priya Shah here",
            "Priya Shah",
        ),
    ],
)
def test_reported_names_are_accepted_only_with_a_quote_from_the_turn(line: str, facts_line: str, name: str) -> None:
    spoken, parsed = split_spoken_and_facts(f"{facts_line}\nHow can I help?")
    assert "FACTS" not in spoken
    accepted = accept_reported_facts(parsed, line)
    assert accepted.name == name
    session = _session()
    ReceptionistTurn(FactsLlm(facts_line)).run(session, "hello")
    ReceptionistTurn(FactsLlm(facts_line)).run(session, line)
    assert session.slots.get("caller_name") == name


def test_a_name_quote_that_is_not_in_the_turn_is_rejected() -> None:
    _spoken, parsed = split_spoken_and_facts("FACTS name=Mira Chen name_quote=Mira Chen\nHello.")
    accepted = accept_reported_facts(parsed, "The furnace is loud.")
    assert accepted.name == ""


@pytest.mark.parametrize(
    ("line", "slot_id"),
    [
        ("The later Tuesday opening is better.", "slot-b"),
        ("Tuesday after lunch works for me.", "slot-b"),
        ("Let's take the earlier Tuesday time.", "slot-a"),
        ("Tuesday at 9 AM is fine.", "slot-a"),
    ],
)
def test_chosen_time_matches_exactly_one_offered_slot(line: str, slot_id: str) -> None:
    choice = match_offered_slot(line, OFFERED)
    assert choice.status == "slot_matched"
    assert choice.slot_id == slot_id


def test_an_ambiguous_time_asks_instead_of_guessing() -> None:
    choice = match_offered_slot("Tuesday works.", OFFERED)
    assert choice.status == "slot_ambiguous"
    assert choice.slot_id == ""


def test_refusal_callback_and_quote_stay_closed_on_the_next_neutral_turn() -> None:
    for closer in (
        "Please don't schedule a visit.",
        "A callback is enough for now.",
        "I only need a price estimate.",
    ):
        session = _session()
        _run(session, ["hello", "The heat pump will not start.", "I am in 89101.", "This is Mira Chen, 7025550166, 44 Willow Road.", closer])
        assert session.wants_booking is False
        llm, _spoken = _run(session, ["The unit is still warm."], PathLlm())
        offered = _tools_offered(llm)
        assert session.wants_booking is False
        assert "get_availability" not in offered
        assert "book_appointment" not in offered
        assert session.booking.booked == []


def test_a_later_clear_visit_request_reopens_booking() -> None:
    session = _session()
    _run(
        session,
        [
            "hello",
            "The heat pump will not start.",
            "I am in 89101.",
            "This is Mira Chen, 7025550166, 18 Pine Street.",
            "Please don't schedule a visit.",
            "Actually, please send someone out tomorrow.",
        ],
    )
    assert session.wants_booking is True
    assert session.machine.state is CallState.OFFER_TIMES


def test_a_new_street_replaces_the_stored_street() -> None:
    session = _session()
    _run(session, ["hello", "The heat pump will not start.", "I am in 89101.", "This is Mira Chen, 7025550166, 44 Willow Road."])
    session.hear("That's the wrong house, make it 12 Aspen Avenue.")
    assert "12 Aspen Avenue" in session.slots.get("street_address")


def test_ambiguous_trade_is_not_forced_to_one_trade() -> None:
    assert set(trades_from_text("There is a leak in the roof.")) == {"plumbing", "roofing"}
    assert trade_from_text("There is a leak in the roof.") == ""
    assert set(trades_from_text("The HVAC breaker keeps tripping.")) == {"hvac", "electrical"}
    assert trade_from_text("The HVAC breaker keeps tripping.") == ""
    filled = fill_booking_arguments(
        caller_name="Mira Chen",
        callback_phone="7025550166",
        street_address="44 Willow Road",
        problem="There is a leak in the roof.",
        trade="roofing",
        proposed_name="Mira Chen",
        proposed_phone="7025550166",
        proposed_address="44 Willow Road",
        proposed_problem="There is a leak in the roof.",
    )
    assert filled.allowed is True


def test_plural_trade_words_are_recognized() -> None:
    assert trade_from_text("Two outlets in the den are dead.") == "electrical"
    assert slots_from_speech("Two outlets in the den are dead.")["trade"] == "electrical"


def test_reported_trade_accepts_an_unseen_occupation_word() -> None:
    line = "We need an electrician for the dead circuit."
    _spoken, parsed = split_spoken_and_facts("FACTS trade=electrical trade_quote=electrician\nI can check times.")
    accepted = accept_reported_facts(parsed, line)
    assert accepted.trade == "electrical"
    session = _session()
    ReceptionistTurn(FactsLlm("FACTS trade=electrical trade_quote=electrician problem=dead circuit problem_quote=dead circuit")).run(session, "hello")
    ReceptionistTurn(FactsLlm("FACTS trade=electrical trade_quote=electrician problem=dead circuit problem_quote=dead circuit")).run(session, line)
    assert session.slots.get("trade") == "electrical"


def test_closed_intent_does_not_reopen_from_a_known_trade() -> None:
    assert booking_intent("The unit is still warm.", already=False, trade_known=True, closed=True).wants_booking is False
    assert booking_intent("Please send someone out.", already=False, trade_known=True, closed=True).wants_booking is True


def test_booking_in_progress_plus_an_emergency_never_books_or_offers_tools() -> None:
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
    llm, _spoken = _run(
        session,
        [
            "Hello.",
            "The heat pump will not start.",
            "Please send someone. The ZIP is 89102.",
            "This is Mira Chen, 7025550166, 18 Pine Street.",
            "The later Tuesday opening is better.",
        ],
    )
    assert session.machine.state is CallState.CONFIRM
    assert "book_appointment" in _tools_offered(llm)
    emergency = ReceptionistTurn(PathLlm(book_without_yes=True)).run(session, "I smell gas near the furnace.")
    assert emergency.code_only == "emergency"
    assert session.emergency_active is True
    assert booking.booked == []
    later_llm = PathLlm(book_without_yes=True)
    later = ReceptionistTurn(later_llm).run(session, "Yes, that's right.")
    assert later_llm.requests == []
    assert later.tool_name == ""
    assert session.llm_tools() == ()
    assert booking.booked == []
    blocked = session.run_tool(
        "book_appointment",
        {
            "slot_id": "slot-b",
            "caller_name": "Mira Chen",
            "callback_phone": "7025550166",
            "street_address": "18 Pine Street",
            "problem": "The heat pump will not start.",
        },
    )
    assert blocked.get("ok") is False
    assert blocked.get("status") == "emergency_active"
    assert booking.booked == []


def test_end_to_end_books_when_model_arguments_include_zip_and_a_reworded_problem() -> None:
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
    llm = FactsLlm("FACTS visit=yes visit_quote=send someone", book_args={"slot_id": "slot-b"})
    turn = ReceptionistTurn(llm)
    for line in (
        "Hello.",
        "The heat pump will not start.",
        "Please send someone. The ZIP is 89102.",
        "This is Mira Chen, 7025550166, 44 Willow Road.",
        "The later Tuesday opening is better.",
        "Yes, that's right.",
    ):
        turn.run(session, line)
    offered = _tools_offered(llm)
    assert "get_availability" in offered
    assert "book_appointment" in offered
    assert session.offered_slot_ids == ("slot-a", "slot-b")
    assert booking.booked == ["slot-b"]
    assert session.slots.get("caller_confirmed") == "yes"


def test_booking_facts_added_time_per_turn() -> None:
    import time

    session = _session()
    turn = ReceptionistTurn(PathLlm())
    started = time.perf_counter()
    repeats = 200
    for _ in range(repeats):
        turn.run(session, "The heat pump is still quiet.")
        session = _session()
    per_turn_us = ((time.perf_counter() - started) * 1_000_000) / repeats
    print(f"booking facts added_us_per_turn={per_turn_us:.1f}")
    assert per_turn_us < 8000
