"""Conversation core for the phone receptionist. No network and no live call path."""

import pytest
from northcrest_ports.voice_cascade import CallControlPort, LlmPort, SttPort, TtsPort
from northcrest_sales.receptionist.fakes import FakeTransfer
from northcrest_sales.receptionist.guards import (
    ArgumentGuard,
    ClaimGuard,
    EmergencyGate,
    ToolPermission,
)
from northcrest_sales.receptionist.session import SAFETY_LINE, CallSession
from northcrest_sales.receptionist.slots import CallerSlots, SpeechFormatter
from northcrest_sales.receptionist.state_machine import (
    SPECS,
    CallEvent,
    CallState,
    CallStateMachine,
    IllegalTransition,
)
from northcrest_sales.receptionist.tools import ALL_TOOLS
from northcrest_sales.receptionist.transfer import HOLD_LINE

TENANT = "tenant-desert-peak"


class HitEmergency:
    def is_emergency(self, text: str) -> bool:
        return "evacuate" in text.lower()


class SafetyOrderPort(FakeTransfer):
    """Fails if the dial starts before the safety line is announced, or if hold was announced."""

    def __init__(self, session: CallSession) -> None:
        super().__init__(answered=True)
        self.session = session
        self.safety_before_dial = False

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        self.safety_before_dial = self.session.safety_announced
        assert self.safety_before_dial is True
        assert self.session.transfer.hold_announced is False
        return super().transfer_to_human(reason, summary)


def test_nine_states_each_define_goal_slots_tools_and_exits() -> None:
    assert {state.value for state in CallState} == {
        "GREET",
        "UNDERSTAND",
        "TRIAGE",
        "COLLECT",
        "OFFER_TIMES",
        "CONFIRM",
        "CLOSE",
        "TRANSFER",
        "EMERGENCY",
    }
    for state in CallState:
        spec = SPECS[state]
        assert spec.goal
        assert spec.exits
        assert spec.instructions
        assert spec.state is state


@pytest.mark.parametrize(
    ("start", "event", "end"),
    [
        (CallState.GREET, CallEvent.CALLER_SPOKE, CallState.UNDERSTAND),
        (CallState.UNDERSTAND, CallEvent.SERVICE_ISSUE, CallState.TRIAGE),
        (CallState.UNDERSTAND, CallEvent.FAQ_DONE, CallState.CLOSE),
        (CallState.TRIAGE, CallEvent.IN_AREA, CallState.COLLECT),
        (CallState.TRIAGE, CallEvent.OUT_OF_AREA, CallState.CLOSE),
        (CallState.COLLECT, CallEvent.CALLBACK_ONLY, CallState.CONFIRM),
        (CallState.OFFER_TIMES, CallEvent.SLOT_SELECTED, CallState.CONFIRM),
        (CallState.OFFER_TIMES, CallEvent.NO_SLOTS, CallState.CONFIRM),
        (CallState.CONFIRM, CallEvent.CONFIRMED, CallState.CLOSE),
        (CallState.CONFIRM, CallEvent.SLOT_TAKEN, CallState.OFFER_TIMES),
        (CallState.TRANSFER, CallEvent.TRANSFER_ANSWERED, CallState.CLOSE),
        (CallState.TRANSFER, CallEvent.TRANSFER_FAILED, CallState.CLOSE),
        (CallState.EMERGENCY, CallEvent.SAFETY_DONE, CallState.TRANSFER),
        (CallState.CLOSE, CallEvent.HANGUP, CallState.CLOSE),
    ],
)
def test_forward_transitions(start: CallState, event: CallEvent, end: CallState) -> None:
    machine = CallStateMachine(booking_enabled=True)
    machine._state = start
    assert machine.apply(event) is end


def test_collect_wants_booking_offers_times_when_booking_is_on() -> None:
    machine = CallStateMachine(booking_enabled=True)
    machine._state = CallState.COLLECT
    assert machine.apply(CallEvent.WANTS_BOOKING) is CallState.OFFER_TIMES


def test_collect_wants_booking_falls_back_to_callback_in_phase_one() -> None:
    machine = CallStateMachine(booking_enabled=False)
    machine._state = CallState.COLLECT
    assert machine.apply(CallEvent.WANTS_BOOKING) is CallState.CONFIRM


@pytest.mark.parametrize("start", list(CallState))
def test_emergency_overrides_every_state(start: CallState) -> None:
    machine = CallStateMachine()
    machine._state = start
    assert machine.apply(CallEvent.EMERGENCY) is CallState.EMERGENCY


@pytest.mark.parametrize("start", list(CallState))
def test_transfer_overrides_every_state(start: CallState) -> None:
    machine = CallStateMachine()
    machine._state = start
    assert machine.apply(CallEvent.TRANSFER) is CallState.TRANSFER


@pytest.mark.parametrize("start", list(CallState))
def test_hangup_closes_every_state(start: CallState) -> None:
    machine = CallStateMachine()
    machine._state = start
    assert machine.apply(CallEvent.HANGUP) is CallState.CLOSE


def test_two_misunderstandings_transfer() -> None:
    machine = CallStateMachine()
    machine._state = CallState.UNDERSTAND
    assert machine.apply(CallEvent.MISUNDERSTOOD) is CallState.UNDERSTAND
    assert machine.apply(CallEvent.MISUNDERSTOOD) is CallState.TRANSFER


def test_illegal_transition_is_rejected() -> None:
    machine = CallStateMachine()
    with pytest.raises(IllegalTransition):
        machine.apply(CallEvent.SLOT_SELECTED)


def test_slots_accept_any_order_and_do_not_overwrite() -> None:
    slots = CallerSlots()
    slots.apply({"street_address": "18 Pine Court", "caller_name": "Lena Ortiz"})
    slots.apply({"callback_phone": "7025550148", "caller_name": "Someone Else"})
    assert slots.get("caller_name") == "Lena Ortiz"
    assert slots.get("street_address") == "18 Pine Court"
    assert slots.get("callback_phone") == "7025550148"
    assert slots.missing(("caller_name", "callback_phone", "street_address")) == ()


def test_never_reask_a_filled_slot() -> None:
    slots = CallerSlots()
    slots.apply({"caller_name": "Lena Ortiz"})
    assert slots.should_ask("caller_name") is False
    assert slots.next_to_ask(("caller_name", "callback_phone")) == "callback_phone"


def test_single_field_correction_leaves_other_slots() -> None:
    slots = CallerSlots()
    slots.apply({"caller_name": "Lena Ortiz", "street_address": "18 Pine Court"})
    slots.correct("street_address", "20 Pine Court")
    assert slots.get("street_address") == "20 Pine Court"
    assert slots.get("caller_name") == "Lena Ortiz"
    assert slots.corrected == "street_address"


def test_speech_formats_phone_time_zip_and_address() -> None:
    speech = SpeechFormatter()
    assert speech.phone("7025550148") == "seven zero two, five five five, zero one four eight"
    assert speech.clock(14, 0) == "two P M"
    assert speech.clock(9, 30) == "nine thirty A M"
    assert speech.zip_code("89101") == "eight nine one zero one"
    assert speech.address("18 Pine St") == "eighteen Pine Street"


def test_keyword_or_classifier_triggers_emergency() -> None:
    gate = EmergencyGate()
    assert gate.triggered("I smell gas in the kitchen") is True
    assert gate.triggered("the outlet is sparking") is True
    assert gate.triggered("there is water near electricity") is True
    assert gate.triggered("the fireplace is fine") is False
    assert gate.triggered("please evacuate the house", HitEmergency()) is True
    assert gate.triggered("the AC is warm", HitEmergency()) is False


def test_tool_permission_follows_the_current_state() -> None:
    permission = ToolPermission()
    assert permission.allowed(CallState.GREET, "transfer_to_human") is False
    assert permission.allowed(CallState.UNDERSTAND, "transfer_to_human") is True
    assert permission.allowed(CallState.UNDERSTAND, "book_appointment") is False
    assert permission.allowed(CallState.OFFER_TIMES, "get_availability") is True
    assert permission.allowed(CallState.CONFIRM, "take_message") is True
    assert permission.allowed(CallState.EMERGENCY, "book_appointment") is False
    assert set(ALL_TOOLS) == {"get_availability", "book_appointment", "transfer_to_human", "take_message"}


def test_argument_guard_rejects_missing_extra_unknown_and_tenant() -> None:
    guard = ArgumentGuard()
    assert guard.check("transfer_to_human", {"reason": "asked", "summary": "AC out"}).allowed is True
    assert guard.check("transfer_to_human", {"reason": "asked"}).allowed is False
    assert guard.check("transfer_to_human", {"reason": "asked", "summary": "AC", "tenant_id": TENANT}).allowed is False
    assert guard.check("take_message", {"reason": "callback", "summary": "no heat", "callback_number": "7025550101", "price": "99"}).allowed is False
    assert guard.check("drop_table", {}).allowed is False
    assert guard.check("get_availability", {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"}).allowed is True


def test_claim_guard_blocks_invented_price_arrival_and_booking() -> None:
    guard = ClaimGuard()
    assert guard.check("The visit is $89 today.").allowed is False
    assert guard.check("We will be there at 3.").allowed is False
    assert guard.check("You're booked for Tuesday.").allowed is False
    allowed = guard.check("You're booked for Tuesday.", [{"confirmed": True}])
    assert allowed.allowed is True
    priced = guard.check("The diagnostic fee is $89.", [{"fee": "89"}])
    assert priced.allowed is True
    arrival = guard.check("We will be there at 3.", [{"arrival": "3 PM"}])
    assert arrival.allowed is True
    assert guard.check("I couldn't confirm whether ZIP 00000 is in our service area.").allowed is True
    assert guard.check("May I have your ZIP code to check if we serve your area?").allowed is True
    assert guard.check("00000 is not in our service area.", [{"in_area": None}]).allowed is False


def test_session_requires_tenant_from_the_verified_call() -> None:
    with pytest.raises(ValueError):
        CallSession("")


def test_session_emergency_keyword_speaks_safety_line() -> None:
    session = CallSession(TENANT, company_name="Desert Peak HVAC")
    port = SafetyOrderPort(session)
    session.transfer_port = port
    session.transfer = session.transfer.__class__(port, published_fee=session.published_fee)
    decision = session.hear("I smell gas near the furnace")
    assert decision.speak == SAFETY_LINE
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert decision.state is CallState.TRANSFER
    later = session.hear("yes, book Tuesday", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert port.dials == 1


def test_session_classifier_alone_triggers_emergency() -> None:
    session = CallSession(TENANT, classifier=HitEmergency())
    port = SafetyOrderPort(session)
    session.transfer_port = port
    session.transfer = session.transfer.__class__(port, published_fee=session.published_fee)
    decision = session.hear("please evacuate now")
    assert decision.speak == SAFETY_LINE
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert decision.state is CallState.TRANSFER
    later = session.hear("can I book a visit", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert port.dials == 1


def test_session_human_request_transfers_from_understand() -> None:
    session = CallSession(TENANT)
    session.hear("my AC is not cooling", slots={"problem_summary": "AC not cooling", "trade": "hvac"})
    decision = session.hear("I want to talk to a person")
    assert decision.transfer is True
    assert decision.state is CallState.TRANSFER


def test_session_collects_slots_out_of_order_and_skips_filled_ones() -> None:
    session = CallSession(TENANT)
    session.hear(
        "AC is out, I'm Lena, zip 89101",
        slots={
            "problem_summary": "AC not cooling",
            "trade": "hvac",
            "urgency": "today",
            "zip_or_area": "89101",
            "caller_name": "Lena Ortiz",
        },
        service_issue=True,
        in_area=True,
    )
    assert session.machine.state is CallState.COLLECT
    assert session.slots.next_to_ask(("caller_name", "callback_phone", "street_address")) == "callback_phone"


def test_session_phase_one_collect_goes_to_confirm_for_callback() -> None:
    session = CallSession(TENANT, booking_enabled=False)
    session.hear("need a plumber", slots={"problem_summary": "leak", "trade": "plumbing"}, service_issue=True)
    session.hear("89101", slots={"urgency": "today", "zip_or_area": "89101"}, in_area=True)
    decision = session.hear(
        "Lena, 7025550148, 18 Pine Street",
        slots={"caller_name": "Lena Ortiz", "callback_phone": "7025550148", "street_address": "18 Pine Street"},
    )
    assert decision.state is CallState.CONFIRM
    assert "Lena Ortiz" in session.readback()
    assert "seven zero two" in session.readback()


def test_session_blocks_invented_price_in_the_reply() -> None:
    session = CallSession(TENANT)
    session.hear("hello")
    decision = session.hear("the AC is warm", reply="A visit is $89.")
    assert decision.blocked_claim
    assert "$89" not in decision.speak


def test_session_tool_check_uses_state_and_arguments() -> None:
    session = CallSession(TENANT)
    session.hear("the AC is warm")
    booking_args = {
        "slot_id": "a",
        "caller_name": "Lena",
        "callback_phone": "7025550101",
        "street_address": "18 Pine",
        "problem": "AC",
    }
    assert session.allow_tool("book_appointment", booking_args) != ""
    session.machine._state = CallState.CONFIRM
    assert session.allow_tool("take_message", {"reason": "callback", "summary": "AC out", "callback_number": "7025550101"}) == ""
    assert session.allow_tool("take_message", {"reason": "callback", "summary": "AC", "callback_number": "7025550101", "tenant_id": TENANT}) != ""


def test_session_does_not_import_the_personal_assistant() -> None:
    from pathlib import Path

    import northcrest_sales.receptionist.session as session_mod

    source = Path(session_mod.__file__ or "").read_text(encoding="utf-8")
    assert "northcrest_assistant" not in source
    assert "ASSISTANT_MODEL" not in source


def test_cascade_ports_are_protocols() -> None:
    for port in (SttPort, LlmPort, TtsPort, CallControlPort):
        assert getattr(port, "_is_protocol", False) is True


def test_every_allowed_tool_has_a_schema() -> None:
    for spec in SPECS.values():
        for name in spec.allowed_tools:
            assert name in ALL_TOOLS


def test_booking_tools_stay_hidden_until_booking_is_enabled() -> None:
    session = CallSession(TENANT, booking_enabled=False)
    session.machine._state = CallState.OFFER_TIMES
    assert {tool.name for tool in session.llm_tools()} == {"transfer_to_human"}
    session.machine._state = CallState.CONFIRM
    assert {tool.name for tool in session.llm_tools()} == {"take_message", "transfer_to_human"}
    enabled = CallSession(TENANT, booking_enabled=True)
    enabled.wants_booking = True
    enabled.in_area = True
    enabled.machine._state = CallState.OFFER_TIMES
    assert {tool.name for tool in enabled.llm_tools()} == {"get_availability", "transfer_to_human"}


def test_published_fee_may_be_spoken_when_configured() -> None:
    guard = ClaimGuard(published_fee="$89 diagnostic")
    assert guard.check("The published fee is $89 diagnostic.").allowed is True
    assert ClaimGuard().check("The published fee is $89 diagnostic.").allowed is False
