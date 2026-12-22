"""Person-needed label, unspoken trailer, and ordinary-turn fact checks."""

from __future__ import annotations

import time

from northcrest_ports.voice_cascade import LlmEvent
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.guards import phrase_is_affirmed
from northcrest_sales.receptionist.label import PersonLabel, speakable_chunk, split_spoken_and_label
from northcrest_sales.receptionist.ordinary import ordinary_turn
from northcrest_sales.receptionist.person_embed import SentenceBank, choose_threshold
from northcrest_sales.receptionist.person_sets import DEVELOPMENT, HELD_OUT
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.structured import encode_reply
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind, VerifierRequest, decide_receptionist_tool_call

TENANT = "tenant-desert-peak"


class _FixedEmbedder:
    """Deterministic vectors for tests. Not a live embedding result."""

    dim = 3

    def embed(self, text: str) -> list[float]:
        low = text.lower()
        if any(word in low for word in ("refund", "money back", "payment returned")):
            return [1.0, 0.0, 0.0]
        if any(word in low for word in ("book", "visit", "hours", "open", "zip")):
            return [0.0, 1.0, 0.0]
        return [0.0, 0.0, 1.0]


def _request(heard: str, label: PersonLabel | None = None) -> VerifierRequest:
    return VerifierRequest(
        state=CallState.UNDERSTAND,
        slots={},
        caller_confirmed=False,
        offered_slot_ids=(),
        booking_enabled=False,
        tool_failures=0,
        block_turns=0,
        heard_text=heard,
        tenant_id=TENANT,
        published_fee="$89",
        person_label=label,
    )


def test_label_is_split_from_speech_and_never_needed_for_a_turn() -> None:
    spoken, label = split_spoken_and_label("I can help with that.\nLABEL reason=refund summary=caller wants money returned")
    assert spoken == "I can help with that."
    assert label.valid is True
    assert label.needs_person is True
    assert "LABEL" not in spoken
    missing, ignored = split_spoken_and_label("The AC is warm.")
    assert missing == "The AC is warm."
    assert ignored.valid is False
    assert "missing" in ignored.message
    bad, malformed = split_spoken_and_label("Okay.\nLABEL needs_person=maybe")
    assert bad == "Okay."
    assert malformed.valid is False
    assert "malformed" in malformed.message


def test_reason_alone_derives_yes_or_no_and_ignores_a_disagreeing_flag() -> None:
    spoken, yes = split_spoken_and_label("LABEL needs_person=no, reason=refund, summary=payment never arrived\nI can help.")
    assert yes.valid is True
    assert yes.needs_person is True
    assert yes.reason == "refund"
    assert spoken == "I can help."
    _spoken, none = split_spoken_and_label("LABEL needs_person=yes, reason=none, summary=hours\nWe open at 8.")
    assert none.valid is True
    assert none.needs_person is False


def test_comma_label_is_valid_and_not_spoken() -> None:
    spoken, label = split_spoken_and_label("LABEL reason=billing, summary=charge on the last visit\nI can look at the account.")
    assert label.valid is True
    assert label.needs_person is True
    assert label.reason == "billing"
    assert spoken == "I can look at the account."
    assert "reason=" not in spoken


def test_missing_prefix_label_is_parsed_and_not_spoken() -> None:
    spoken, label = split_spoken_and_label("reason=refund, summary=wants the payment returned\nI can help.")
    assert label.valid is True
    assert label.reason == "refund"
    assert spoken == "I can help."
    assert "reason=" not in spoken


def test_later_fields_on_the_same_line_do_not_enter_the_summary() -> None:
    _spoken, label = split_spoken_and_label("LABEL reason=none, summary=hours question, zip=89101\nWe open at 8.")
    assert label.valid is True
    assert label.summary == "hours question"
    assert label.needs_person is False


def test_stream_holds_back_the_label_marker() -> None:
    spoken, pending = speakable_chunk("Please hold. LABEL reason=refund", "")
    assert spoken == "Please hold. "
    assert pending.startswith("LABEL")
    first, held = speakable_chunk("rea", "")
    assert first == ""
    assert held == "rea"
    spoken_piece, pending = speakable_chunk("son=billing, summary=bill\nPlease hold.", held)
    assert "reason=" not in spoken_piece
    assert "Please hold." in spoken_piece


def test_valid_label_requires_transfer_and_bad_label_does_not_break_the_turn() -> None:
    needed = decide_receptionist_tool_call(
        _request("What's the damage for a new condenser?", PersonLabel(True, "price_quote", "asks for a replacement price", True, "ok"))
    )
    assert needed.kind is DecisionKind.REQUIRE
    assert needed.reason_code == "label_needs_person"
    assert needed.action == "transfer_to_human"
    ignored = decide_receptionist_tool_call(_request("The AC is warm", PersonLabel(False, "none", "", False, "ignored")))
    assert ignored.kind is DecisionKind.ALLOW
    assert ignored.reason_code == "no_tool"


def test_ordinary_facts_block_a_label_transfer_and_a_person_request_still_transfers() -> None:
    visit = decide_receptionist_tool_call(_request("Please send a plumber this afternoon.", PersonLabel(True, "person", "wants someone out", True, "ok")))
    assert visit.kind is DecisionKind.ALLOW
    fee = decide_receptionist_tool_call(_request("What is the service-call charge?", PersonLabel(True, "price_quote", "asks the fee", True, "ok")))
    assert fee.kind is DecisionKind.ALLOW
    callback = decide_receptionist_tool_call(_request("Please call me back this evening.", PersonLabel(True, "person", "wants a callback", True, "ok")))
    assert callback.kind is DecisionKind.ALLOW
    person = decide_receptionist_tool_call(
        _request("Please send a plumber, and I want to talk to a manager.", PersonLabel(True, "person", "asks for a manager", True, "ok"))
    )
    assert person.kind is DecisionKind.REQUIRE
    assert ordinary_turn("Please send a plumber this afternoon.", "$89") is True
    assert ordinary_turn("Why is the upstairs vent blowing warm air?", "$89") is False


def test_turn_does_not_speak_the_label_and_transfers_on_a_needed_reason() -> None:
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(kind="text", text=encode_reply("I can check that.", person_reason="refund", person_summary="wants money returned")),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "What's the damage for a new condenser?")
    assert "LABEL" not in spoken.text
    assert "reason=" not in spoken.text
    assert spoken.code_only == "transfer"
    assert spoken.label_valid is True
    assert spoken.label_spoken is False
    assert session.machine.state is CallState.TRANSFER


def test_turn_loop_strips_a_comma_label_split_across_chunks() -> None:
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(kind="text", text=encode_reply("We open at 8.", person_reason="none", person_summary="hours question")[:20]),
                LlmEvent(kind="text", text=encode_reply("We open at 8.", person_reason="none", person_summary="hours question")[20:]),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "The AC is warm.")
    assert spoken.label_valid is True
    assert spoken.label_needs_person is False
    assert "LABEL" not in spoken.text
    assert "reason=" not in spoken.text
    assert "We open at 8." in spoken.text
    assert spoken.label_spoken is False


def test_turn_loop_strips_a_label_with_a_missing_prefix() -> None:
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(kind="text", text=encode_reply("I can book that visit.", person_reason="none", person_summary="booking")),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "The AC is not cooling. Please book a visit.")
    assert spoken.label_valid is True
    assert "reason=" not in spoken.text
    assert "I can book that visit." in spoken.text
    assert spoken.label_spoken is False


def test_malformed_label_leaves_the_spoken_turn_in_place() -> None:
    llm = FakeReceptionistLlm(
        script=[[LlmEvent(kind="text", text=encode_reply("What is going on with the system?", person_reason="nope")), LlmEvent(kind="done")]]
    )
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "The AC is warm.")
    assert "LABEL" not in spoken.text
    assert "person_reason" not in spoken.text
    assert spoken.code_only == ""
    assert spoken.label_valid is False
    assert "What is going on with the system?" in spoken.text
    assert session.machine.state is not CallState.TRANSFER


def test_negated_transfer_mentions_do_not_transfer_but_mixed_requests_do() -> None:
    session = CallSession(TENANT)
    assert session.hear("I don't need a refund, just book me.").transfer is False
    session = CallSession(TENANT)
    assert session.hear("I do not need to talk to a person. What time do you open?").transfer is False
    session = CallSession(TENANT)
    assert session.hear("No complaints today. The system just needs a checkup.").transfer is False
    session = CallSession(TENANT)
    assert session.hear("I don't need a refund, I want to talk to a manager.").transfer is True
    session = CallSession(TENANT)
    emergency = session.hear("I smell gas")
    assert emergency.emergency is True


def test_missing_refund_and_later_refund_request_transfer() -> None:
    assert phrase_is_affirmed("I never got a refund", "refund") is True
    session = CallSession(TENANT)
    assert session.hear("I never got a refund").transfer is True
    assert phrase_is_affirmed("I don't smell gas but I want a refund", "refund") is True
    session = CallSession(TENANT)
    mixed = session.hear("I don't smell gas but I want a refund")
    assert mixed.emergency is False
    assert mixed.transfer is True
    session = CallSession(TENANT)
    assert session.hear("Forget the billing stuff, I want to book").transfer is False
    session = CallSession(TENANT)
    assert session.hear("I smell gas").emergency is True


def test_diagnosis_question_transfers_and_a_visit_with_a_symptom_does_not() -> None:
    session = CallSession(TENANT)
    assert session.hear("Why is the upstairs vent blowing warm air?").transfer is True
    session = CallSession(TENANT)
    assert session.hear("The heater clicks. Please book a visit.").transfer is False
    session = CallSession(TENANT)
    assert session.hear("Please send a technician this afternoon.").transfer is False


def test_held_out_set_is_separate_from_development_and_examples() -> None:
    held = {row.text for row in HELD_OUT}
    development = {row.text for row in DEVELOPMENT}
    assert held.isdisjoint(development)
    assert len([row for row in HELD_OUT if row.needs_person]) >= 8
    assert len([row for row in HELD_OUT if not row.needs_person]) >= len([row for row in HELD_OUT if row.needs_person])
    from northcrest_sales.receptionist.person_embed import NON_TRANSFER_EXAMPLES, TRANSFER_EXAMPLES

    examples = {sentence for sentences in TRANSFER_EXAMPLES.values() for sentence in sentences} | set(NON_TRANSFER_EXAMPLES)
    assert held.isdisjoint(examples)


def test_threshold_uses_development_rows_only() -> None:
    bank = SentenceBank(_FixedEmbedder())
    threshold = choose_threshold(bank, DEVELOPMENT)
    assert 0.5 <= threshold <= 0.95


def test_label_split_timing_is_small() -> None:
    raw = "I can help with that. LABEL reason=none summary="
    started = time.perf_counter()
    for _ in range(5000):
        split_spoken_and_label(raw)
    elapsed_us = ((time.perf_counter() - started) * 1_000_000) / 5000
    print(f"label_split_us={elapsed_us:.3f}")
    assert elapsed_us < 1000
