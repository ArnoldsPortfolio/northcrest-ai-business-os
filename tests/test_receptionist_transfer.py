"""Tool contract, shared transfer control, slot offers, and streamed duplicates."""

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.fakes import FakeTransfer
from northcrest_sales.receptionist.offers import OfferGuard
from northcrest_sales.receptionist.session import SAFETY_LINE, CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.stream import SentenceStream
from northcrest_sales.receptionist.transfer import HOLD_LINE
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"


def test_model_triggered_transfer_when_code_did_not_see_a_request() -> None:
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
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "I have a question about the work you did last year")
    assert spoken.code_only == "transfer"
    assert spoken.tool_name == "transfer_to_human"
    assert "connect you" in spoken.text
    assert session.transfer_summary
    assert session.machine.state is CallState.TRANSFER


def test_code_transfers_when_the_model_would_have_missed_it() -> None:
    llm = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="Sure, I can keep helping."), LlmEvent(kind="done")]])
    session = CallSession(TENANT)
    session.hear("the AC is warm")
    spoken = ReceptionistTurn(llm).run(session, "I want to talk to a person")
    assert llm.requests == []
    assert spoken.code_only == "transfer"
    assert session.machine.state is CallState.TRANSFER
    assert "connect you" in spoken.text


def test_ordinary_booking_call_does_not_transfer() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "The AC is not cooling and I need someone tomorrow.")
    assert spoken.code_only == ""
    assert session.machine.state is not CallState.TRANSFER
    assert session.urgent_callback is False


def test_unanswered_transfer_takes_an_urgent_callback() -> None:
    port = FakeTransfer(answered=False)
    session = CallSession(TENANT, transfer_port=port)
    session.slots.apply({"caller_name": "Lena Ortiz", "callback_phone": "7025550101", "problem_summary": "no heat"})
    decision = session.hear("Please transfer me to a representative")
    assert decision.transfer is True
    assert session.urgent_callback is True
    assert port.messages
    assert port.messages[0]["urgent"] is True
    assert "call you back" in decision.speak
    assert session.transfer_summary


def test_repeated_tool_failures_force_a_transfer() -> None:
    session = CallSession(TENANT)
    session.hear("the AC is warm")
    session.transfer.note_tool_failure()
    session.transfer.note_tool_failure()
    decision = session.hear("the house is still hot")
    assert decision.transfer is True
    assert session.machine.state is CallState.TRANSFER


def test_emergency_still_overrides_a_transfer_request() -> None:
    port = FakeTransfer(answered=True)
    session = CallSession(TENANT, transfer_port=port)
    decision = session.hear("I smell gas, transfer me to a person")
    assert decision.speak == SAFETY_LINE
    assert HOLD_LINE not in decision.speak
    assert decision.allowed_tools == ()
    assert decision.emergency is True
    assert decision.transfer is True
    assert session.safety_announced is True
    assert session.transfer.hold_announced is False
    assert port.dials == 1
    assert decision.state is CallState.TRANSFER
    later = session.hear("please book me for tomorrow", wants_booking=True)
    assert later.emergency is True
    assert later.allowed_tools == ()
    assert port.dials == 1


def test_offer_guard_keeps_at_most_two_returned_slots() -> None:
    guard = OfferGuard()
    result = {
        "slots": [
            {"slot_id": "slot-a", "spoken": "Tuesday at 9 AM"},
            {"slot_id": "slot-b", "spoken": "Tuesday at 1 PM"},
            {"slot_id": "slot-c", "spoken": "Wednesday at 10 AM"},
        ]
    }
    assert "Wednesday" not in guard.check("I have Tuesday at 9 AM, Tuesday at 1 PM, or Wednesday at 10 AM.", result)
    assert guard.check("I have Tuesday at 9 AM or Tuesday at 1 PM.", result) == "I have Tuesday at 9 AM or Tuesday at 1 PM."


def test_booking_claim_stays_blocked_until_the_tool_confirms() -> None:
    session = CallSession(TENANT, booking_enabled=True)
    session.machine._state = CallState.CONFIRM
    checked = session.guard_reply("You're booked for Tuesday.", [{"confirmed": False, "booked": False}])
    assert checked.blocked_claim
    assert "booked" not in checked.speak.lower() or "not booked" in checked.speak.lower()


def test_streamed_duplicate_is_dropped_before_a_sentence_is_handed_on() -> None:
    stream = SentenceStream()
    first = stream.feed("Sorry, that's stressful. ")
    assert first == ["Sorry, that's stressful."]
    second = stream.feed("Is this urgent?\nSorry, that's stressful. ")
    assert second == ["Is this urgent?"]
    third = stream.feed("Is this urgent?")
    assert third == []
    assert stream.handed == ["Sorry, that's stressful.", "Is this urgent?"]
    assert stream.dropped


def test_turn_hands_on_only_the_first_copy_of_a_doubled_stream() -> None:
    doubled = "Sorry, that's stressful. Is this urgent?\nSorry, that's stressful. Is this urgent?"
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(kind="text", text="Sorry, that's stressful. "),
                LlmEvent(kind="text", text="Is this urgent?\n"),
                LlmEvent(kind="text", text="Sorry, that's stressful. "),
                LlmEvent(kind="text", text="Is this urgent?"),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "the AC is warm")
    assert spoken.handed_sentences == ("Sorry, that's stressful.", "Is this urgent?")
    assert spoken.text == "Sorry, that's stressful. Is this urgent?"
    assert spoken.raw_text == doubled
    assert spoken.doubled is True
