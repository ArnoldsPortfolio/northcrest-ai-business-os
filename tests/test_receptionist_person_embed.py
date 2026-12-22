"""Conversation-path embedding match, tenant isolation, and late results."""

from __future__ import annotations

import time

from northcrest_ports.voice_cascade import LlmEvent
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.label import PersonLabel
from northcrest_sales.receptionist.person_match import PersonExamples, PersonMatcher, TenantSentenceBank
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind, VerifierRequest, decide_receptionist_tool_call

TENANT = "tenant-desert-peak"
OTHER = "tenant-red-mesa"


class _WordEmbedder:
    """Deterministic vectors for tests. Not a live embedding result."""

    def __init__(self, delay_s: float = 0.0) -> None:
        self.delay_s = delay_s

    def embed(self, text: str) -> list[float]:
        if self.delay_s:
            time.sleep(self.delay_s)
        low = text.lower()
        if "refund" in low or "money back" in low or "payment returned" in low or "give back the money" in low:
            return [1.0, 0.0, 0.0]
        if "book" in low or "hours" in low or "open" in low:
            return [0.0, 1.0, 0.0]
        return [0.0, 0.0, 1.0]


def _matcher(delay_s: float = 0.0, timeout_s: float = 0.4, tenant: str = TENANT) -> PersonMatcher:
    examples = PersonExamples(
        {"refund": ("Please give back the money for that visit.",)},
        ("Please book a visit for tomorrow morning.",),
    )
    bank = TenantSentenceBank(tenant, _WordEmbedder(delay_s), examples)
    return PersonMatcher(bank, threshold=0.8, timeout_s=timeout_s)


def test_tenant_bank_rejects_another_company() -> None:
    bank = TenantSentenceBank(TENANT, _WordEmbedder())
    try:
        bank.guess(OTHER, "I need a refund", 0.8)
    except ValueError as exc:
        assert "tenant" in str(exc)
    else:
        raise AssertionError("expected tenant mismatch")


def test_company_examples_stay_on_that_company() -> None:
    custom = PersonExamples({"refund": ("Please give back the money for that visit.",)}, ("Please book a visit.",))
    bank = TenantSentenceBank(TENANT, _WordEmbedder(), custom)
    other = TenantSentenceBank(OTHER, _WordEmbedder())
    assert bank.tenant_id != other.tenant_id
    assert bank.guess(TENANT, "I need a refund", 0.8).needs_person is True


def test_embedding_timeout_leaves_label_and_rules_in_place() -> None:
    session = CallSession(TENANT, person_matcher=_matcher(delay_s=0.2, timeout_s=0.01))
    session.start_person_match("I need a refund")
    session.finish_person_match(speech_started=False)
    assert session.embedding_needs_person is False
    assert "time limit" in session.embedding_message or "failed" in session.embedding_message


def test_match_after_speech_started_is_ignored() -> None:
    session = CallSession(TENANT, person_matcher=_matcher(delay_s=0.15, timeout_s=0.4))
    session.start_person_match("I need a refund")
    time.sleep(0.02)
    session.note_speech_started()
    time.sleep(0.2)
    session.finish_person_match(speech_started=True)
    assert session.embedding_needs_person is False
    assert "after speech" in session.embedding_message


def test_either_label_or_embedding_can_require_a_transfer() -> None:
    label_only = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=False,
            tool_failures=0,
            block_turns=0,
            heard_text="The AC is warm",
            tenant_id=TENANT,
            person_label=PersonLabel(True, "refund", "wants money returned", True, "ok"),
            embedding_needs_person=False,
        )
    )
    embed_only = decide_receptionist_tool_call(
        VerifierRequest(
            state=CallState.UNDERSTAND,
            slots={},
            caller_confirmed=False,
            offered_slot_ids=(),
            booking_enabled=False,
            tool_failures=0,
            block_turns=0,
            heard_text="The AC is warm",
            tenant_id=TENANT,
            person_label=PersonLabel(False, "none", "", True, "ok"),
            embedding_needs_person=True,
            embedding_reason="refund",
        )
    )
    assert label_only.kind is DecisionKind.REQUIRE
    assert embed_only.kind is DecisionKind.REQUIRE
    assert embed_only.reason_code == "embedding_needs_person"


def test_turn_transfers_when_embedding_flags_a_person_and_the_label_does_not() -> None:
    llm = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="LABEL needs_person=no reason=none summary="), LlmEvent(kind="done")]])
    session = CallSession(TENANT, person_matcher=_matcher())
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "I want my money back.")
    assert spoken.code_only == "transfer" or session.machine.state is CallState.TRANSFER
