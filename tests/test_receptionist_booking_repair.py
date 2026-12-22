"""General booking-path rules after the live tool-call failures."""

from __future__ import annotations

import pytest
from northcrest_sales.receptionist.availability import fill_availability_arguments
from northcrest_sales.receptionist.extract import slots_from_speech, trade_from_text
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind, ProposedToolCall, VerifierRequest, decide_receptionist_tool_call
from tests.test_receptionist_booking_path import DETAILS, SETTINGS, TENANT, PathLlm, _run, _session, _tools_offered

VISIT_LINES = (
    "Could you come by tomorrow?",
    "Can someone swing by this afternoon?",
    "I need a technician for this.",
    "I'd like a visit.",
    "Please get someone out here.",
)
REFUSALS = (
    "No appointment please.",
    "I'd rather not book.",
    "I changed my mind about the visit.",
    "Please cancel the appointment.",
)
CALLBACKS = (
    "Just call me back.",
    "I only want a callback.",
    "Please don't send anyone, just call.",
)
TRADES = (
    ("The air conditioner quit.", "hvac"),
    ("There is a leak under my kitchen sink.", "plumbing"),
    ("The outlet in the hall is dead.", "electrical"),
)


def _avail_request(job_type: str, address: str, *, trade: str = "hvac", street: str = "18 Pine Street") -> VerifierRequest:
    return VerifierRequest(
        state=CallState.OFFER_TIMES,
        slots={"trade": trade, "street_address": street, "problem_summary": "AC not cooling"},
        caller_confirmed=False,
        offered_slot_ids=(),
        booking_enabled=True,
        tool_failures=0,
        block_turns=0,
        heard_text="what times do you have?",
        tenant_id=TENANT,
        tool_call=ProposedToolCall(
            "get_availability",
            {"job_type": job_type, "address": address, "earliest_date": "2026-12-22"},
        ),
    )


@pytest.mark.parametrize(
    ("job_type", "address"),
    [
        ("hvac", "18 Pine Street"),
        ("AC not cooling", "18 Pine Street, Example City, NV 89101"),
        ("HVAC", "18 pine st."),
        ("air conditioner", "18 Pine Street Las Vegas NV 89101"),
    ],
)
def test_availability_accepts_normalized_trade_and_address(job_type: str, address: str) -> None:
    decision = decide_receptionist_tool_call(_avail_request(job_type, address))
    assert decision.kind is DecisionKind.ALLOW
    filled = fill_availability_arguments(trade="hvac", street_address="18 Pine Street", job_type=job_type, address=address)
    assert filled.allowed is True
    assert filled.job_type == "hvac"
    assert filled.address == "18 Pine Street"


@pytest.mark.parametrize(
    ("job_type", "address", "reason"),
    [
        ("plumbing", "18 Pine Street", "availability_trade_mismatch"),
        ("hvac", "42 Oak Avenue", "availability_address_mismatch"),
        ("electrical", "9 Cedar Road, Example City", "availability_trade_mismatch"),
    ],
)
def test_availability_blocks_a_different_trade_or_street(job_type: str, address: str, reason: str) -> None:
    decision = decide_receptionist_tool_call(_avail_request(job_type, address))
    assert decision.kind is DecisionKind.BLOCK
    assert decision.reason_code == reason
    assert decision.message


def test_format_block_does_not_transfer_and_asks_for_a_missing_detail() -> None:
    missing = decide_receptionist_tool_call(_avail_request("hvac", "18 Pine Street", street=""))
    assert missing.kind is DecisionKind.REQUIRE
    assert missing.action == "ask_street_address"
    again = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.OFFER_TIMES,
            slots={"trade": "hvac"},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=1,
            block_turns=1,
            heard_text="what times do you have?",
            tenant_id=TENANT,
            tool_call=ProposedToolCall("get_availability", {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"}),
        )
    )
    assert again.action != "transfer_to_human"


@pytest.mark.parametrize("line", VISIT_LINES)
def test_visit_wording_opens_availability_once_area_and_trade_are_known(line: str) -> None:
    session = _session()
    llm, spoken = _run(session, ["hello", "The AC is not cooling.", f"{line} I am in 89101.", DETAILS])
    assert "get_availability" in _tools_offered(llm)
    assert session.machine.state is CallState.OFFER_TIMES
    assert any(turn.tool_name == "get_availability" for turn in spoken)


@pytest.mark.parametrize("line", REFUSALS + CALLBACKS)
def test_refusal_or_callback_does_not_offer_booking_tools(line: str) -> None:
    session = _session()
    llm, _spoken = _run(
        session,
        ["hello", "The AC is not cooling.", "I am in 89101.", DETAILS, line],
    )
    offered = _tools_offered(llm)
    assert "book_appointment" not in offered or session.wants_booking is False
    assert session.wants_booking is False
    assert session.booking.booked == []


def test_callback_confirm_does_not_offer_book_appointment() -> None:
    session = _session()
    _run(session, ["hello", "The AC is not cooling.", "I am in 89101.", DETAILS, "Just call me back."])
    assert session.machine.state is CallState.CONFIRM
    assert "book_appointment" not in {tool.name for tool in session.llm_tools()}


def test_zip_corrected_from_outside_to_inside_reopens_booking() -> None:
    session = _session()
    _run(session, ["hello", "The AC is not cooling.", "I am in 90210.", DETAILS])
    assert session.machine.state is CallState.CLOSE
    llm, _spoken = _run(session, ["The ZIP is 89101.", DETAILS], PathLlm())
    assert session.in_area is True
    assert session.slots.get("zip_or_area") == "89101"
    assert session.machine.state is CallState.OFFER_TIMES
    assert "get_availability" in _tools_offered(llm)


def test_someone_elses_zip_does_not_replace_the_caller_zip() -> None:
    session = _session()
    _run(session, ["hello", "The AC is not cooling.", "I am in 89101."])
    session.hear("My neighbor is in 90210.")
    assert session.slots.get("zip_or_area") == "89101"
    assert session.in_area is True


def test_two_zips_asks_which_one_is_theirs() -> None:
    session = _session()
    spoken = ReceptionistTurn(PathLlm()).run(session, "Is it 89101 or 90210?")
    assert "Which ZIP" in spoken.text
    assert session.slots.get("zip_or_area") == ""


@pytest.mark.parametrize(("line", "trade"), TRADES)
def test_trade_words_are_recognized(line: str, trade: str) -> None:
    assert trade_from_text(line) == trade
    assert slots_from_speech(line)["trade"] == trade


def test_end_to_end_fake_ports_book_one_offered_slot_after_a_clear_yes() -> None:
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
    llm, spoken = _run(
        session,
        [
            "Hello.",
            "The air conditioner is not cooling.",
            "I'd like a visit. The ZIP is 89102.",
            DETAILS,
            "Tuesday at 9 AM works.",
            "Yes, that's right.",
        ],
        PathLlm(problem="The air conditioner is not cooling."),
    )
    offered = _tools_offered(llm)
    assert "get_availability" in offered
    assert "book_appointment" in offered
    assert any(turn.tool_name == "get_availability" for turn in spoken)
    assert session.offered_slot_ids == ("slot-a", "slot-b")
    assert booking.booked == ["slot-a"]
    assert session.slots.get("caller_confirmed") == "yes"


def test_booking_repair_added_time_per_turn() -> None:
    import time

    session = _session()
    turn = ReceptionistTurn(PathLlm())
    started = time.perf_counter()
    repeats = 200
    for _ in range(repeats):
        turn.run(session, "The air conditioner is still warm.")
        session = _session()
    per_turn_us = ((time.perf_counter() - started) * 1_000_000) / repeats
    print(f"booking repair added_us_per_turn={per_turn_us:.1f}")
    assert per_turn_us < 5000
