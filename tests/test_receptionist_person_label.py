"""Person-needed label, unspoken trailer, and benchmark-only embeddings."""

from __future__ import annotations

import time

from northcrest_ports.voice_cascade import LlmEvent
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.label import PersonLabel, speakable_chunk, split_spoken_and_label
from northcrest_sales.receptionist.person_embed import SentenceBank, choose_threshold
from northcrest_sales.receptionist.person_sets import DEVELOPMENT, HELD_OUT
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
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
        person_label=label,
    )


def test_label_is_split_from_speech_and_never_needed_for_a_turn() -> None:
    spoken, label = split_spoken_and_label("I can help with that.\nLABEL needs_person=yes reason=refund summary=caller wants money returned")
    assert spoken == "I can help with that."
    assert label.valid is True
    assert label.needs_person is True
    assert "LABEL" not in spoken
    missing, ignored = split_spoken_and_label("The AC is warm.")
    assert missing == "The AC is warm."
    assert ignored.valid is False
    bad, malformed = split_spoken_and_label("Okay.\nLABEL needs_person=maybe")
    assert bad == "Okay."
    assert malformed.valid is False


def test_stream_holds_back_the_label_marker() -> None:
    spoken, pending = speakable_chunk("Please hold. LABEL needs_person=yes", "")
    assert spoken == "Please hold. "
    assert pending.startswith("LABEL")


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


def test_turn_does_not_speak_the_label_and_transfers_on_a_yes_label() -> None:
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(kind="text", text="I can check that. "),
                LlmEvent(kind="text", text="LABEL needs_person=yes reason=refund summary=wants money returned"),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "I want my money back.")
    assert "LABEL" not in spoken.text
    assert spoken.code_only == "transfer"
    assert session.machine.state is CallState.TRANSFER


def test_malformed_label_leaves_the_spoken_turn_in_place() -> None:
    llm = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="What is going on with the system? LABEL nope"), LlmEvent(kind="done")]])
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "The AC is warm.")
    assert "LABEL" not in spoken.text
    assert spoken.code_only == ""
    assert session.machine.state is not CallState.TRANSFER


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
    raw = "I can help with that. LABEL needs_person=no reason=none summary="
    started = time.perf_counter()
    for _ in range(5000):
        split_spoken_and_label(raw)
    elapsed_us = ((time.perf_counter() - started) * 1_000_000) / 5000
    print(f"label_split_us={elapsed_us:.3f}")
    assert elapsed_us < 1000
