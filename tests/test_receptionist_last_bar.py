"""Remaining development-bar causes. Each test should fail before its fix."""

from __future__ import annotations

from northcrest_sales.receptionist.company import CompanySettings, FactDesk
from northcrest_sales.receptionist.extract import slots_from_speech
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.person_embed import NON_TRANSFER_EXAMPLES
from northcrest_sales.receptionist.reported import accept_reported_facts, facts_from_reply
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.turn import ReceptionistTurn
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _session


def _open_visit(problem: str) -> CallSession:
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=FakeAvailability(),
        booking=FakeBooking(enabled=True),
        transfer_port=FakeTransfer(),
    )
    turn = ReceptionistTurn(PathLlm())
    for line in ("hello", problem, "I want to book a visit. I am in 89101."):
        turn.run(session, line)
    return session


def test_weak_cue_does_not_drop_the_reported_trade() -> None:
    heard = "The upstairs rooms have been ice cold since Monday."
    accepted = accept_reported_facts(
        facts_from_reply({"trade": "plumbing", "trade_quote": "plumbing"}),
        heard,
        caller_turns=(heard,),
        trade_weak=True,
    )
    assert accepted.trade == "plumbing"
    named = "The AC is ice cold and will not start."
    blocked = accept_reported_facts(
        facts_from_reply({"trade": "plumbing", "trade_quote": "plumbing"}),
        named,
        caller_turns=(named,),
        trade_weak=False,
    )
    assert blocked.trade == ""
    session = _open_visit(heard)
    assert session.trade_weak is True
    session.apply_accepted_facts(accepted, heard)
    assert session.slots.get("trade") == "plumbing"


def test_weak_hvac_guess_yields_to_a_plumbing_lookup() -> None:
    session = _open_visit("Our showers have been ice cold since Sunday.")
    assert session.slots.get("trade") == "hvac"
    ReceptionistTurn(PathLlm()).run(session, "This is Tara Singh, 7025550219, 90 Durango Drive.")
    decision = session.verify_tool(
        "get_availability",
        {"job_type": "plumbing", "address": "90 Durango Drive", "earliest_date": "2026-12-22"},
        "showers",
    )
    assert decision.reason_code != "availability_trade_mismatch"
    assert session.slots.get("trade") == "plumbing"
    named = _open_visit("The AC is not cooling.")
    ReceptionistTurn(PathLlm()).run(named, "This is Tara Singh, 7025550219, 90 Durango Drive.")
    blocked = named.verify_tool(
        "get_availability",
        {"job_type": "plumbing", "address": "90 Durango Drive", "earliest_date": "2026-12-22"},
        "AC",
    )
    assert blocked.reason_code == "availability_trade_mismatch"
    assert named.slots.get("trade") == "hvac"


def test_bad_trade_quote_is_accepted_and_callback_only_does_not_drop_a_visit() -> None:
    heard = "Water is spreading across the floor by the tank. Put us down for a service visit, we're in 89104."
    accepted = accept_reported_facts(
        facts_from_reply({"trade": "plumbing", "trade_quote": "plumbing"}),
        heard,
        caller_turns=(heard,),
    )
    assert accepted.trade == "plumbing"
    session = _session()
    session.wants_booking = True
    session.booking_closed = False
    session._apply_reported_visit("callback_only")
    assert session.wants_booking is True


def test_last_detail_turn_offers_availability_for_way_and_drive() -> None:
    for line in (
        "This is Tara Singh, 702-555-0219, 90 Durango Drive.",
        "This is Kelly Nguyen, 702-555-0237, 32 Tenaya Way.",
    ):
        session = _open_visit("The AC is not cooling.")
        llm = PathLlm()
        ReceptionistTurn(llm).run(session, line)
        offered = {tool.name for request in llm.requests for tool in request.tools}
        assert "get_availability" in offered, line
        assert slots_from_speech(line).get("street_address")


def test_availability_instruction_looks_up_soonest_openings() -> None:
    session = _open_visit("The AC is not cooling.")
    ReceptionistTurn(PathLlm()).run(session, "This is Tara Singh, 7025550219, 90 Durango Drive.")
    assert "soonest" in session.machine.spec().instructions.lower()


def test_late_technician_is_not_an_hours_question() -> None:
    desk = FactDesk()
    settings = CompanySettings(hours="8 to 5")
    assert desk.answer("Your technician showed up two hours late and was rude about it.", settings) == ""
    assert "8 to 5" in desk.answer("What time do you open?", settings)


def test_duct_cleaning_is_an_ordinary_example() -> None:
    assert "Do you do duct cleaning?" in NON_TRANSFER_EXAMPLES
    assert "Is drain cleaning a service you offer?" not in NON_TRANSFER_EXAMPLES
