"""Failing causes from the development retest. Each test names one cause."""

from __future__ import annotations

from northcrest_sales.receptionist.availability import fill_availability_arguments
from northcrest_sales.receptionist.extract import trade_from_text
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.guards import EmergencyGate
from northcrest_sales.receptionist.reported import accept_reported_facts, facts_from_reply
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.transfer import TransferControl
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import ProposedToolCall, VerifierRequest, decide_receptionist_tool_call
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _run, _session


def _ready() -> CallSession:
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=FakeAvailability(),
        booking=FakeBooking(enabled=True),
        transfer_port=FakeTransfer(),
        published_fee="$89",
    )
    _run(
        session,
        [
            "hello",
            "The AC is not cooling.",
            "I want to book a visit. I am in 89101.",
            "This is Lena Ortiz, 7025550148, 18 Pine Street.",
        ],
    )
    return session


def test_time_chosen_before_slots_arrive_is_matched_after_availability() -> None:
    session = _ready()
    assert session.offered_slot_ids
    session.offered_slot_ids = ()
    session.last_availability = {}
    session.slots.values.pop("selected_slot_id", None)
    session.hear("Tuesday at 9 AM.")
    assert session.slots.get("selected_slot_id") == ""
    session.run_tool("get_availability", {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"})
    assert session.slots.get("selected_slot_id") == "slot-a"


def test_changing_the_time_during_readback_does_not_transfer() -> None:
    session = _ready()
    session.hear("Tuesday at 9 AM.")
    session.mark_readback("Lena Ortiz, Tuesday at 9 AM. Does that sound right?")
    args = {
        "slot_id": "slot-b",
        "caller_name": "Lena Ortiz",
        "callback_phone": "7025550148",
        "street_address": "18 Pine Street",
        "problem": "The AC is not cooling.",
    }
    changed = "Actually, can we change that to Tuesday at 1 PM instead?"
    session.hear(changed)
    first = session.verify_tool("book_appointment", args, changed)
    assert first.reason_code != "repeated_failures"
    session.tools_called_this_turn = ()
    session.hear("Yes, go ahead.")
    second = session.verify_tool("book_appointment", {**args, "slot_id": session.slots.get("selected_slot_id") or "slot-b"}, "Yes, go ahead.")
    assert second.action != "transfer_to_human"
    assert second.reason_code != "repeated_failures"


def test_closed_trade_is_accepted_without_a_quote_when_words_do_not_contradict() -> None:
    accepted = accept_reported_facts(
        facts_from_reply({"trade": "plumbing", "visit": "wants_visit", "visit_quote": "service visit"}),
        "Water is spreading across the floor by the tank. Put us down for a service visit, we're in 89104.",
    )
    assert accepted.trade == "plumbing"


def test_weak_ice_cold_rule_does_not_block_a_plumbing_lookup() -> None:
    assert trade_from_text("Our showers have been ice cold since Sunday.") == "hvac"
    filled = fill_availability_arguments(
        trade="hvac",
        street_address="18 Pine Street",
        job_type="plumbing",
        address="18 Pine Street",
        trade_weak=True,
    )
    assert filled.allowed is True


def test_last_detail_turn_offers_availability_on_that_turn() -> None:
    session = _session()
    turn = ReceptionistTurn(PathLlm())
    for line in ("hello", "The AC is not cooling.", "I want to book a visit. I am in 89101."):
        turn.run(session, line)
    llm = PathLlm()
    ReceptionistTurn(llm).run(session, "Riley Chen, 7025550166, 31 Horizon Ridge Lane.")
    offered = {tool.name for request in llm.requests for tool in request.tools}
    assert "get_availability" in offered


def test_ordinary_transfer_tool_is_blocked_and_a_person_request_is_not() -> None:
    ordinary = decide_receptionist_tool_call(
        VerifierRequest(
            state=__import__("northcrest_sales.receptionist.state_machine", fromlist=["CallState"]).CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="Please push my appointment back to next Monday.",
            tenant_id=TENANT,
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "model asked", "summary": "move appointment"}),
        )
    )
    assert ordinary.allowed is False
    person = decide_receptionist_tool_call(
        VerifierRequest(
            state=ordinary and __import__("northcrest_sales.receptionist.state_machine", fromlist=["CallState"]).CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="I want to talk to a person.",
            tenant_id=TENANT,
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "caller asked for a person", "summary": "asks for a person"}),
        )
    )
    assert person.allowed is True


def test_visit_fee_question_and_negated_warranty_do_not_transfer() -> None:
    control = TransferControl(FakeTransfer(), published_fee="$89")
    assert control.code_wants_transfer("What do you charge just to come look at a problem?") == ""
    assert control.code_wants_transfer("This isn't about the warranty, I just need a plumber to come out.") == ""


def test_smoke_line_is_not_detected_on_this_branch() -> None:
    assert EmergencyGate().triggered("Oh no, now there's smoke coming from the water heater.") is False
