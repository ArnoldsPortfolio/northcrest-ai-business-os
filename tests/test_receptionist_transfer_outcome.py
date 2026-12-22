"""Transfer outcome correctness: hold before dial, honest save failure, emergency handoff."""

import time

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.fakes import FakeTransfer
from northcrest_sales.receptionist.session import SAFETY_LINE, CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.transfer import CALLBACK_LINE, EMERGENCY_FOLLOW_UP_LINE, FOLLOW_UP_LINE, HOLD_LINE, TransferControl
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind

TENANT = "tenant-desert-peak"


class HoldOrderPort(FakeTransfer):
    """Fails the test if the dial starts before the hold line is announced."""

    def __init__(self, *, answered: bool = True) -> None:
        super().__init__(answered=answered)
        self.control: TransferControl | None = None
        self.hold_before_dial = False

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        assert self.control is not None
        self.hold_before_dial = self.control.hold_announced
        assert self.hold_before_dial is True
        return super().transfer_to_human(reason, summary)


def test_unanswered_and_unsaved_message_does_not_promise_hold() -> None:
    port = FakeTransfer(answered=False, saved=False)
    session = CallSession(TENANT, transfer_port=port)
    session.slots.apply({"caller_name": "Lena Ortiz", "callback_phone": "7025550101"})
    decision = session.hear("Please transfer me to a representative")
    assert decision.transfer is True
    assert HOLD_LINE in decision.speak
    assert FOLLOW_UP_LINE in decision.speak
    assert CALLBACK_LINE not in decision.speak
    assert "I have your message" not in decision.speak
    assert session.needs_follow_up is True
    assert session.last_transfer_plan is not None
    assert session.last_transfer_plan.status == "needs_follow_up"
    assert session.last_transfer_plan.saved is False
    assert port.messages


def test_hold_line_is_announced_before_the_port_dials() -> None:
    port = HoldOrderPort(answered=True)
    session = CallSession(TENANT, transfer_port=port)
    port.control = session.transfer
    decision = session.hear("I want to talk to a person")
    assert port.hold_before_dial is True
    assert decision.speak == HOLD_LINE
    assert port.dials == 1


def test_unanswered_saved_callback_hears_hold_then_callback() -> None:
    port = FakeTransfer(answered=False, saved=True)
    session = CallSession(TENANT, transfer_port=port)
    decision = session.hear("Please transfer me to a representative")
    assert decision.speak == f"{HOLD_LINE} {CALLBACK_LINE}"
    assert session.needs_follow_up is False
    assert session.last_transfer_plan is not None
    assert session.last_transfer_plan.saved is True


class SafetyOrderPort(FakeTransfer):
    """Fails if an emergency dial starts before the safety line is announced."""

    def __init__(self, session: CallSession, *, answered: bool = True, saved: bool = True) -> None:
        super().__init__(answered=answered, saved=saved)
        self.session = session
        self.safety_before_dial = False

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        self.safety_before_dial = self.session.safety_announced
        assert self.safety_before_dial is True
        assert self.session.transfer.hold_announced is False
        return super().transfer_to_human(reason, summary)


def test_emergency_speaks_safety_then_starts_the_shared_transfer() -> None:
    session = CallSession(TENANT)
    port = SafetyOrderPort(session, answered=True)
    session.transfer_port = port
    session.transfer = TransferControl(port)
    decision = session.hear("I smell gas near the furnace")
    assert decision.speak == SAFETY_LINE
    assert SAFETY_LINE == "Please get to a safe place and call 911 or your utility now. I am alerting the on-call team."
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert decision.state is CallState.TRANSFER
    later = session.hear("book me for Tuesday", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert port.dials == 1


def test_mid_booking_emergency_speaks_safety_and_stops_booking() -> None:
    session = CallSession(TENANT, booking_enabled=True)
    port = SafetyOrderPort(session, answered=True)
    session.transfer_port = port
    session.transfer = TransferControl(port)
    session.hear("hello")
    session.hear(
        "the AC is out",
        slots={"problem_summary": "AC not cooling", "trade": "hvac", "urgency": "today", "zip_or_area": "89101"},
        service_issue=True,
        in_area=True,
    )
    session.hear(
        "Lena, 7025550101, 18 Pine Street",
        slots={"caller_name": "Lena Ortiz", "callback_phone": "7025550101", "street_address": "18 Pine Street"},
        wants_booking=True,
        in_area=True,
    )
    assert session.machine.state in {CallState.OFFER_TIMES, CallState.CONFIRM}
    decision = session.hear("wait, I smell gas in the kitchen")
    assert decision.speak == SAFETY_LINE
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert decision.state is CallState.TRANSFER
    later = session.hear("yes that time works", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert session.booking.booked == []
    assert port.dials == 1


def test_unanswered_emergency_without_a_saved_message_uses_the_safe_follow_up() -> None:
    session = CallSession(TENANT)
    port = SafetyOrderPort(session, answered=False, saved=False)
    session.transfer_port = port
    session.transfer = TransferControl(port)
    session.slots.apply({"caller_name": "Lena Ortiz", "callback_phone": "7025550101"})
    decision = session.hear("I smell gas near the furnace")
    assert decision.speak == f"{SAFETY_LINE} {EMERGENCY_FOLLOW_UP_LINE}"
    assert decision.speak.startswith(SAFETY_LINE)
    assert FOLLOW_UP_LINE not in decision.speak
    assert "Please stay on the line" not in decision.speak
    assert CALLBACK_LINE not in decision.speak
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert session.last_transfer_plan is not None
    assert session.last_transfer_plan.saved is False
    assert session.last_transfer_plan.needs_follow_up is True
    assert decision.state is CallState.CLOSE


def test_run_tool_blocks_booking_after_an_emergency() -> None:
    port = FakeTransfer(answered=True)
    session = CallSession(TENANT, booking_enabled=True, transfer_port=port)
    session.hear("I smell gas near the furnace")
    blocked = session.run_tool(
        "book_appointment",
        {
            "slot_id": "slot-a",
            "caller_name": "Lena Ortiz",
            "callback_phone": "7025550101",
            "street_address": "18 Pine Street",
            "problem": "AC not cooling",
        },
    )
    assert blocked["ok"] is False
    assert blocked["reason"] == "emergency_active"
    assert session.booking.booked == []
    availability = session.run_tool("get_availability", {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"})
    assert availability["reason"] == "emergency_active"
    transfer = session.run_tool("transfer_to_human", {"reason": "model asked", "summary": "ignored"})
    assert transfer["reason"] == "emergency_active"
    message = session.run_tool("take_message", {"reason": "emergency", "summary": "gas", "callback_number": "7025550101"})
    assert message["reason"] == "emergency_active"
    assert port.dials == 1
    assert session.emergency_active is True


def test_non_emergency_wording_stays_the_same() -> None:
    answered = CallSession(TENANT, transfer_port=FakeTransfer(answered=True))
    assert answered.hear("I want to talk to a person").speak == HOLD_LINE
    saved = CallSession(TENANT, transfer_port=FakeTransfer(answered=False, saved=True))
    assert saved.hear("Please transfer me to a representative").speak == f"{HOLD_LINE} {CALLBACK_LINE}"
    unsaved = CallSession(TENANT, transfer_port=FakeTransfer(answered=False, saved=False))
    unsaved_speak = unsaved.hear("Please transfer me to a representative").speak
    assert unsaved_speak == f"{HOLD_LINE} {FOLLOW_UP_LINE}"
    assert EMERGENCY_FOLLOW_UP_LINE not in unsaved_speak
    assert "Once you are safe" not in unsaved_speak


def test_unanswered_emergency_saves_an_urgent_message_without_the_hold_line() -> None:
    session = CallSession(TENANT)
    port = SafetyOrderPort(session, answered=False, saved=True)
    session.transfer_port = port
    session.transfer = TransferControl(port)
    session.slots.apply({"caller_name": "Lena Ortiz", "callback_phone": "7025550101"})
    decision = session.hear("I smell gas near the furnace")
    assert decision.speak == f"{SAFETY_LINE} {CALLBACK_LINE}"
    assert decision.speak.startswith(SAFETY_LINE)
    assert HOLD_LINE not in decision.speak
    assert FOLLOW_UP_LINE not in decision.speak
    assert EMERGENCY_FOLLOW_UP_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert port.safety_before_dial is True
    assert port.dials == 1
    assert port.messages
    assert port.messages[0]["urgent"] is True
    assert session.last_transfer_plan is not None
    assert session.last_transfer_plan.saved is True
    assert decision.state is CallState.CLOSE
    later = session.hear("can someone come today", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert port.dials == 1


def test_model_code_and_verifier_triggers_share_begin_transfer() -> None:
    model_port = FakeTransfer(answered=True)
    model_session = CallSession(TENANT, transfer_port=model_port)
    model_session.hear("hello")
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(
                    kind="tool_calls",
                    tool_calls=(
                        LlmToolCall(
                            id="t1",
                            name="transfer_to_human",
                            arguments={"reason": "warranty question", "summary": "Lena asked about a warranty"},
                        ),
                    ),
                ),
                LlmEvent(kind="done"),
            ]
        ]
    )
    model_spoken = ReceptionistTurn(llm).run(model_session, "I have a question about the work you did last year")
    assert model_spoken.code_only == "transfer"
    assert model_port.dials == 1
    assert model_spoken.tool_result["answered"] is True

    code_port = FakeTransfer(answered=True)
    code_session = CallSession(TENANT, transfer_port=code_port)
    code_spoken = ReceptionistTurn(FakeReceptionistLlm()).run(code_session, "I want to talk to a person")
    assert code_spoken.code_only == "transfer"
    assert code_port.dials == 1

    verifier_port = FakeTransfer(answered=True)
    verifier_session = CallSession(TENANT, transfer_port=verifier_port)
    verifier_session.hear("hello")
    quiet = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="Sure, I can keep helping."), LlmEvent(kind="done")]])
    verifier_spoken = ReceptionistTurn(quiet).run(verifier_session, "I need a refund")
    needed = verifier_session.verify_no_tool("I need a refund")
    assert needed.kind is DecisionKind.REQUIRE
    assert verifier_spoken.code_only == "transfer"
    assert verifier_port.dials == 1


def test_a_second_transfer_on_the_same_call_does_not_dial_again() -> None:
    port = FakeTransfer(answered=True)
    session = CallSession(TENANT, transfer_port=port)
    first = session.begin_transfer("caller asked for a person", "Lena asked for a person")
    second = session.begin_transfer("caller asked for a person", "Lena asked for a person")
    assert port.dials == 1
    assert first.answered is True
    assert second.answered is True
    assert second.status == "answered"


def test_transfer_control_overhead_stays_small() -> None:
    port = FakeTransfer(answered=True)
    control = TransferControl(port)
    started = time.perf_counter()
    for _ in range(2000):
        control.code_wants_transfer("I want to talk to a person")
    elapsed_ms = (time.perf_counter() - started) * 1000
    per_turn_us = (elapsed_ms / 2000) * 1000
    assert per_turn_us < 500
