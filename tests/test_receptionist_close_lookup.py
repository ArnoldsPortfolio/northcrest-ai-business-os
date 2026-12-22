"""Close a booked visit, speak a stored result, and keep trades separate from job types."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.booking import fill_booking_arguments
from northcrest_sales.receptionist.fakes import FakeAvailability, FakeBooking, FakeTransfer
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.structured import encode_reply
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import ProposedToolCall, VerifierRequest, decide_receptionist_tool_call
from tests.test_receptionist_booking_path import SETTINGS, TENANT, PathLlm, _run, _session


class RecordingAvailability(FakeAvailability):
    """Records the earliest date passed to each lookup."""

    def __init__(self) -> None:
        self.dates: list[str] = []

    def get_availability(self, job_type: str, address: str, earliest_date: str) -> dict:
        self.dates.append(earliest_date)
        return super().get_availability(job_type, address, earliest_date)


class EmptyFollowUpLlm:
    """Calls availability, then returns an empty follow-up reply."""

    def __init__(self) -> None:
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        names = {tool.name for tool in request.tools}
        if request.tool_results:
            yield LlmEvent(kind="text", text="")
            yield LlmEvent(kind="done")
            return
        if "get_availability" in names:
            yield LlmEvent(
                kind="tool_calls",
                tool_calls=(
                    LlmToolCall(
                        id="avail_empty",
                        name="get_availability",
                        arguments={"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"},
                    ),
                ),
            )
            yield LlmEvent(kind="done")
            return
        yield LlmEvent(kind="text", text=encode_reply("What is the ZIP code for the service address?"))
        yield LlmEvent(kind="done")


class SilentOfferLlm:
    """Talks about openings and never calls get_availability."""

    def __init__(self) -> None:
        self.requests: list[LlmTurnRequest] = []

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self.requests.append(request)
        yield LlmEvent(kind="text", text=encode_reply("I'll check the soonest openings."))
        yield LlmEvent(kind="done")


def _booked() -> tuple[CallSession, FakeBooking]:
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
            "Yes, that's right.",
        ],
    )
    return session, booking


def test_successful_booking_closes_and_is_not_offered_again() -> None:
    session, booking = _booked()
    assert booking.booked == ["slot-a"]
    assert session.machine.state is CallState.CLOSE
    llm = PathLlm()
    spoken = ReceptionistTurn(llm).run(session, "Thanks, that works.")
    offered = {tool.name for request in llm.requests for tool in request.tools}
    assert "book_appointment" not in offered
    assert "say yes" not in spoken.text.lower()
    assert "those details are right" not in spoken.text.lower()


def test_changing_a_booked_visit_takes_a_message() -> None:
    session, booking = _booked()
    spoken = ReceptionistTurn(PathLlm()).run(session, "Please move that visit to Wednesday afternoon.")
    assert booking.booked == ["slot-a"]
    assert session.transfer_port.messages
    assert "moved" not in spoken.text.lower()
    assert "changed" not in spoken.text.lower()


def test_a_second_different_visit_may_start_a_new_offer() -> None:
    session, booking = _booked()
    llm = PathLlm()
    ReceptionistTurn(llm).run(session, "I also need a separate visit for a leaking kitchen sink.")
    offered = {tool.name for request in llm.requests for tool in request.tools}
    assert booking.booked == ["slot-a"]
    assert "get_availability" in offered or session.machine.state in {CallState.OFFER_TIMES, CallState.COLLECT, CallState.UNDERSTAND}


def test_empty_availability_follow_up_speaks_the_stored_openings() -> None:
    session = _session()
    turn = ReceptionistTurn(EmptyFollowUpLlm())
    for line in ("hello", "The AC is not cooling.", "I want to book a visit. I am in 89101."):
        turn.run(session, line)
    spoken = turn.run(session, "This is Lena Ortiz, 7025550148, 18 Pine Street.")
    assert spoken.text.strip()
    assert "Tuesday" in spoken.text
    assert session.offered_slot_ids
    yes = ReceptionistTurn(PathLlm()).run(session, "Yes, that's right.")
    assert session.booking.booked == []
    assert yes.tool_name != "book_appointment" or not yes.tool_result.get("booked")


def test_weak_job_type_is_not_stored_as_the_trade() -> None:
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
    for line in (
        "hello",
        "The upstairs rooms have been ice cold since Monday.",
        "I want to book a visit. I am in 89101.",
        "This is Tara Singh, 7025550219, 90 Durango Drive.",
    ):
        turn.run(session, line)
    session.trade_weak = True
    decision = session.verify_tool(
        "get_availability",
        {"job_type": "hot water problem", "address": "90 Durango Drive", "earliest_date": "2026-12-22"},
        "hot water",
    )
    assert session.slots.get("trade") in {"hvac", "plumbing", "electrical", "roofing", "pest"}
    assert session.slots.get("trade") != "hot water problem"
    filled = fill_booking_arguments(
        caller_name="Tara Singh",
        callback_phone="7025550219",
        street_address="90 Durango Drive",
        problem="The upstairs rooms have been ice cold since Monday.",
        trade=session.slots.get("trade"),
        proposed_name="Tara Singh",
        proposed_phone="7025550219",
        proposed_address="90 Durango Drive",
        proposed_problem="hot water problem",
        trade_weak=True,
    )
    assert filled.allowed is True
    named = fill_booking_arguments(
        caller_name="Tara Singh",
        callback_phone="7025550219",
        street_address="90 Durango Drive",
        problem="The AC is not cooling.",
        trade="hvac",
        proposed_name="Tara Singh",
        proposed_phone="7025550219",
        proposed_address="90 Durango Drive",
        proposed_problem="the kitchen sink is leaking",
        trade_weak=False,
    )
    assert named.allowed is False
    assert named.reason_code != "slot_mismatch"
    mismatch = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.CONFIRM,
            slots={
                "caller_name": "Tara Singh",
                "callback_phone": "7025550219",
                "street_address": "90 Durango Drive",
                "problem_summary": "The AC is not cooling.",
                "trade": "hvac",
                "selected_slot_id": "slot-a",
            },
            caller_confirmed=True,
            offered_slot_ids=("slot-a",),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="Yes, that's right.",
            tenant_id=TENANT,
            tool_call=ProposedToolCall(
                "book_appointment",
                {
                    "slot_id": "slot-a",
                    "caller_name": "Tara Singh",
                    "callback_phone": "7025550219",
                    "street_address": "90 Durango Drive",
                    "problem": "the kitchen sink is leaking",
                },
            ),
        )
    )
    assert mismatch.reason_code != "slot_mismatch"
    assert "trade" in mismatch.reason_code or mismatch.reason_code == "booking_problem_mismatch"
    assert decision.reason_code != "slot_mismatch"


def test_code_looks_up_openings_when_the_model_does_not() -> None:
    availability = RecordingAvailability()
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=availability,
        booking=FakeBooking(enabled=True),
        transfer_port=FakeTransfer(),
    )
    silent = SilentOfferLlm()
    turn = ReceptionistTurn(silent)
    for line in ("hello", "The AC is not cooling.", "I want to book a visit. I am in 89101."):
        turn.run(session, line)
    spoken = turn.run(session, "This is Lena Ortiz, 7025550148, 18 Pine Street.")
    assert availability.dates
    assert session.offered_slot_ids
    assert spoken.text.strip()
    assert "which day" not in spoken.text.lower()


def test_a_named_day_is_passed_to_the_lookup() -> None:
    availability = RecordingAvailability()
    session = CallSession(
        TENANT,
        company_name="Desert Peak HVAC",
        booking_enabled=True,
        settings=SETTINGS,
        availability=availability,
        booking=FakeBooking(enabled=True),
        transfer_port=FakeTransfer(),
    )
    turn = ReceptionistTurn(SilentOfferLlm())
    for line in (
        "hello",
        "The AC is not cooling.",
        "I want to book a visit on Wednesday. I am in 89101.",
        "This is Lena Ortiz, 7025550148, 18 Pine Street.",
    ):
        turn.run(session, line)
    today = date.today()
    expected = (today + timedelta(days=(2 - today.weekday()) % 7)).isoformat()
    assert availability.dates
    assert availability.dates[-1] == expected


def test_moving_a_service_visit_is_not_transferred() -> None:
    decision = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="I'd like to move my Tuesday service to Wednesday.",
            tenant_id=TENANT,
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "model asked", "summary": "move service"}),
        )
    )
    assert decision.allowed is False
    person = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=True,
            tool_failures=0,
            block_turns=0,
            heard_text="I want to talk to a person. I need to move my Tuesday service.",
            tenant_id=TENANT,
            tool_call=ProposedToolCall("transfer_to_human", {"reason": "caller asked for a person", "summary": "asks for a person"}),
        )
    )
    assert person.allowed is True
