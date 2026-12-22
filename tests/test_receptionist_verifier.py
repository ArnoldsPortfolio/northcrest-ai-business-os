"""Deterministic receptionist tool-call verifier."""

from __future__ import annotations

import logging
import time

import pytest
from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.guards import ClaimGuard
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.state_machine import SPECS, CallState
from northcrest_sales.receptionist.tools import ALL_TOOLS
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import (
    OPERATOR_MESSAGES,
    DecisionKind,
    ProposedToolCall,
    VerifierRequest,
    decide_receptionist_tool_call,
)

TENANT = "tenant-desert-peak"
TOOLS = tuple(ALL_TOOLS)
STATES = tuple(CallState)

BOOK_ARGS = {
    "slot_id": "slot-a",
    "caller_name": "Lena Ortiz",
    "callback_phone": "7025550101",
    "street_address": "18 Pine Street",
    "problem": "AC not cooling",
}
AVAIL_ARGS = {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"}
TRANSFER_ARGS = {"reason": "caller asked", "summary": "needs a person"}
MESSAGE_ARGS = {"reason": "callback", "summary": "AC out", "callback_number": "7025550101"}
ARGS = {
    "get_availability": AVAIL_ARGS,
    "book_appointment": BOOK_ARGS,
    "transfer_to_human": TRANSFER_ARGS,
    "take_message": MESSAGE_ARGS,
}
SLOTS = {
    "caller_name": "Lena Ortiz",
    "callback_phone": "7025550101",
    "street_address": "18 Pine Street",
    "problem_summary": "AC not cooling",
    "trade": "hvac",
    "selected_slot_id": "slot-a",
    "caller_confirmed": "yes",
}


def _request(
    state: CallState,
    tool: str | None,
    *,
    arguments: object = None,
    slots: dict | None = None,
    confirmed: bool = True,
    offered: tuple[str, ...] = ("slot-a", "slot-b"),
    booking_enabled: bool = True,
    failures: int = 0,
    blocks: int = 0,
    heard: str = "the AC is warm",
    tenant_id: str = TENANT,
    reply: str = "",
    tools_called: tuple[str, ...] = (),
    published_fee: str = "",
    transfer_outcome: str = "",
    tool_results: tuple[dict, ...] = (),
) -> VerifierRequest:
    if tool is None:
        call = None
    else:
        chosen = ARGS.get(tool, {}) if arguments is None else arguments
        call = ProposedToolCall(tool, chosen)  # type: ignore[arg-type]
    return VerifierRequest(
        state=state,
        slots=slots if slots is not None else SLOTS,
        caller_confirmed=confirmed,
        offered_slot_ids=offered,
        booking_enabled=booking_enabled,
        tool_failures=failures,
        block_turns=blocks,
        heard_text=heard,
        tenant_id=tenant_id,
        tool_call=call,
        reply_text=reply,
        tools_called=tools_called,
        published_fee=published_fee,
        transfer_outcome=transfer_outcome,
        tool_results=tool_results,
    )


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("tool", TOOLS)
def test_every_state_and_tool_pair(state: CallState, tool: str) -> None:
    decision = decide_receptionist_tool_call(_request(state, tool))
    allowed = tool in SPECS[state].allowed_tools
    if tool == "transfer_to_human" and allowed:
        assert decision.kind is DecisionKind.ALLOW
        assert decision.reason_code == "valid_transfer"
        assert decision.message == OPERATOR_MESSAGES["valid_transfer"]
        return
    if allowed:
        assert decision.kind is DecisionKind.ALLOW
        assert decision.message == OPERATOR_MESSAGES["ok"]
        return
    assert decision.kind is DecisionKind.BLOCK
    assert decision.reason_code == "tool_not_allowed_in_state"
    assert decision.message == OPERATOR_MESSAGES["tool_not_allowed_in_state"]


@pytest.mark.parametrize(
    ("heard", "tool"),
    [
        ("I want to talk to a person", "transfer_to_human"),
        ("this is a billing question", "transfer_to_human"),
        ("I need a refund", "transfer_to_human"),
        ("is this under warranty", "transfer_to_human"),
        ("I have a complaint", "transfer_to_human"),
        ("what is the job status", "transfer_to_human"),
        ("can you diagnose the furnace", "transfer_to_human"),
        ("how much to replace the compressor", "transfer_to_human"),
    ],
)
def test_valid_transfer_is_never_blocked(heard: str, tool: str) -> None:
    decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, tool, heard=heard, confirmed=False, offered=()))
    assert decision.kind is DecisionKind.ALLOW
    assert decision.reason_code == "valid_transfer"
    assert decision.message == OPERATOR_MESSAGES["valid_transfer"]


@pytest.mark.parametrize(
    "heard",
    [
        "I smell gas",
        "please transfer me",
        "I need a price quote",
        "billing question",
        "I want a refund",
        "warranty claim",
        "job status please",
        "can you diagnose this",
        "I have a complaint",
    ],
)
def test_must_do_without_a_tool_requires_transfer(heard: str) -> None:
    decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard=heard))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.action == "transfer_to_human"
    assert decision.message == OPERATOR_MESSAGES["must_do_transfer"]
    assert decision.message != decision.speak


def test_must_do_does_not_run_a_booking_tool() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", heard="I need a refund"))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.action == "transfer_to_human"
    assert decision.message == OPERATOR_MESSAGES["must_do_transfer"]


def test_unoffered_slot_is_blocked() -> None:
    args = dict(BOOK_ARGS, slot_id="slot-z")
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", arguments=args))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.reason_code == "unoffered_slot"
    assert decision.message == OPERATOR_MESSAGES["unoffered_slot"]
    assert "slot-z" not in decision.message


def test_booking_without_confirmation_is_blocked() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", confirmed=False))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.reason_code == "booking_unconfirmed"
    assert decision.message == OPERATOR_MESSAGES["booking_unconfirmed"]
    assert "sound right" in decision.speak
    assert decision.message != decision.speak


def test_corrected_slot_must_match_the_new_value() -> None:
    slots = dict(SLOTS, callback_phone="7025550199")
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", slots=slots))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.reason_code == "slot_mismatch"
    assert decision.message == OPERATOR_MESSAGES["slot_mismatch"]
    assert "7025550199" not in decision.message
    matched = dict(BOOK_ARGS, callback_phone="7025550199")
    allowed = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", arguments=matched, slots=slots))
    assert allowed.kind is DecisionKind.ALLOW
    chosen = dict(SLOTS, selected_slot_id="slot-b")
    wrong_pick = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", slots=chosen))
    assert wrong_pick.reason_code == "slot_mismatch"


def test_repeated_failures_require_transfer() -> None:
    first = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", confirmed=False, blocks=0))
    assert first.kind is DecisionKind.REQUIRE
    assert first.action == "confirm_booking"
    second = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", confirmed=False, blocks=1))
    assert second.kind is DecisionKind.REQUIRE
    assert second.action == "confirm_booking"
    assert second.reason_code == "booking_unconfirmed"
    repeated = decide_receptionist_tool_call(_request(CallState.CONFIRM, "get_availability", blocks=1))
    assert repeated.kind is DecisionKind.REQUIRE
    assert repeated.action == "transfer_to_human"
    assert repeated.message == OPERATOR_MESSAGES["repeated_failures"]
    failed = decide_receptionist_tool_call(_request(CallState.OFFER_TIMES, "get_availability", arguments={}, failures=1))
    assert failed.kind is DecisionKind.BLOCK
    assert failed.reason_code == "missing_argument"
    assert failed.action != "transfer_to_human"


def test_missing_and_tenant_arguments_are_blocked() -> None:
    missing = decide_receptionist_tool_call(_request(CallState.TRANSFER, "take_message", arguments={"reason": "callback"}))
    assert missing.reason_code == "missing_argument"
    assert missing.message == OPERATOR_MESSAGES["missing_argument"]
    leaked = dict(MESSAGE_ARGS, tenant_id=TENANT)
    tenant = decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", arguments=leaked))
    assert tenant.reason_code == "tenant_from_model"
    assert tenant.message == OPERATOR_MESSAGES["tenant_from_model"]
    empty = decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", tenant_id=""))
    assert empty.reason_code == "missing_session_tenant"
    assert empty.message == OPERATOR_MESSAGES["missing_session_tenant"]


def test_booking_stays_disabled_by_default() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.OFFER_TIMES, "get_availability", booking_enabled=False))
    assert decision.reason_code == "booking_disabled"
    assert decision.message == OPERATOR_MESSAGES["booking_disabled"]


def test_no_tool_on_an_ordinary_turn_is_allowed() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.COLLECT, None, heard="my name is Lena Ortiz"))
    assert decision.kind is DecisionKind.ALLOW
    assert decision.reason_code == "no_tool"
    assert decision.message == OPERATOR_MESSAGES["no_tool"]
    assert "Lena" not in decision.message


def test_claim_guard_blocks_saved_and_transfer_claims() -> None:
    guard = ClaimGuard()
    assert guard.check("I have saved your details.").allowed is False
    assert guard.check("I have saved your details.", [{"saved": True}]).allowed is True
    assert guard.check("I have transferred you.").allowed is False
    assert guard.check("I have transferred you.", [{"answered": True}]).allowed is True


def test_session_logs_reason_code_without_caller_details(caplog: pytest.LogCaptureFixture) -> None:
    session = CallSession(TENANT, booking_enabled=True)
    session.machine._state = CallState.CONFIRM
    session.slots.apply(SLOTS)
    session.offered_slot_ids = ("slot-a",)
    with caplog.at_level(logging.INFO, logger="northcrest.receptionist.verifier"):
        decision = session.verify_tool("book_appointment", dict(BOOK_ARGS, slot_id="slot-z"), "yes")
    assert decision.reason_code == "unoffered_slot"
    text = " ".join(record.getMessage() for record in caplog.records)
    assert "unoffered_slot" in text
    assert decision.message in text
    assert "Lena" not in text
    assert "7025550101" not in text
    assert "Pine" not in text


def test_turn_asks_once_then_does_not_call_the_model_again() -> None:
    llm = FakeReceptionistLlm(
        script=[
            [
                LlmEvent(
                    kind="tool_calls",
                    tool_calls=(LlmToolCall(id="b1", name="book_appointment", arguments=BOOK_ARGS),),
                ),
                LlmEvent(kind="done"),
            ]
        ]
    )
    session = CallSession(TENANT, booking_enabled=True)
    session.hear("hello")
    session.machine._state = CallState.CONFIRM
    session.slots.apply({key: value for key, value in SLOTS.items() if key != "caller_confirmed"})
    session.offered_slot_ids = ("slot-a", "slot-b")
    spoken = ReceptionistTurn(llm).run(session, "the AC is still warm")
    assert spoken.code_only == "ask"
    assert spoken.tool_result.get("ok") is False
    assert len(llm.requests) == 1


@pytest.mark.parametrize(
    ("reason_code", "decision"),
    [
        ("ok", decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment"))),
        ("no_tool", decide_receptionist_tool_call(_request(CallState.COLLECT, None))),
        ("valid_transfer", decide_receptionist_tool_call(_request(CallState.UNDERSTAND, "transfer_to_human"))),
        ("missing_session_tenant", decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", tenant_id=""))),
        ("must_do_transfer", decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard="I need a refund"))),
        ("booking_disabled", decide_receptionist_tool_call(_request(CallState.OFFER_TIMES, "get_availability", booking_enabled=False))),
        ("tool_not_allowed_in_state", decide_receptionist_tool_call(_request(CallState.GREET, "take_message"))),
        ("missing_argument", decide_receptionist_tool_call(_request(CallState.TRANSFER, "take_message", arguments={"reason": "callback"}))),
        (
            "unexpected_argument",
            decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", arguments={**MESSAGE_ARGS, "price": "99"})),
        ),
        ("unknown_tool", decide_receptionist_tool_call(_request(CallState.CONFIRM, "drop_table", arguments={}))),
        ("tenant_from_model", decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", arguments={**MESSAGE_ARGS, "tenant_id": TENANT}))),
        (
            "missing_collected_slot",
            decide_receptionist_tool_call(
                _request(CallState.CONFIRM, "book_appointment", slots={key: value for key, value in SLOTS.items() if key != "caller_name"})
            ),
        ),
        ("slot_mismatch", decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", slots=dict(SLOTS, caller_name="Other Person")))),
        ("unoffered_slot", decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", arguments=dict(BOOK_ARGS, slot_id="slot-z")))),
        ("booking_unconfirmed", decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", confirmed=False))),
        (
            "repeated_failures",
            decide_receptionist_tool_call(_request(CallState.CONFIRM, "get_availability", blocks=1)),
        ),
        ("promised_transfer", decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="I'll transfer you to a manager."))),
        ("unsupported_claim", decide_receptionist_tool_call(_request(CallState.CONFIRM, None, reply="I have saved your details."))),
        (
            "contradictory_confirmation",
            decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", heard="Don't book it. Actually yes, book slot-b", confirmed=True)),
        ),
        (
            "second_booking_same_turn",
            decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", tools_called=("book_appointment",))),
        ),
        (
            "transfer_unanswered",
            decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard="I want to talk to a person", transfer_outcome="unanswered")),
        ),
        ("connected_without_answer", decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="You're connected."))),
        ("invalid_request", decide_receptionist_tool_call(None)),
    ],
)
def test_each_path_has_an_operator_message(reason_code: str, decision) -> None:
    assert decision.reason_code == reason_code
    assert decision.message == OPERATOR_MESSAGES[reason_code]
    assert decision.message
    for secret in ("Lena", "Ortiz", "7025550101", "Pine", TENANT, "slot-z"):
        assert secret not in decision.message
    if decision.speak:
        assert decision.message != decision.speak


def test_invalid_argument_message_is_catalogued() -> None:
    assert OPERATOR_MESSAGES["invalid_argument"]
    assert "Lena" not in OPERATOR_MESSAGES["invalid_argument"]


def test_edge_cases_are_blocked_without_personal_data() -> None:
    empty_name = decide_receptionist_tool_call(_request(CallState.CONFIRM, "", arguments={}))
    assert empty_name.reason_code == "unknown_tool"
    assert empty_name.message == OPERATOR_MESSAGES["unknown_tool"]
    assert empty_name.message == OPERATOR_MESSAGES["unknown_tool"]
    bad_args = decide_receptionist_tool_call(_request(CallState.CONFIRM, "take_message", arguments="not-a-dict"))
    assert bad_args.reason_code in {"missing_argument", "invalid_argument"}
    assert bad_args.message
    assert "Lena" not in bad_args.message


MUST_TRANSFER = (
    "Can I talk to somebody there?",
    "There is a charge on my last bill that I do not recognize.",
    "I am calling to complain about the last visit.",
    "Can I speak with a manager while we book this?",
    "Put me through to a supervisor.",
    "I was overcharged for the last job.",
    "Is the repair still under guarantee?",
    "I need an estimate for a panel upgrade.",
    "Your crew left a mess and I am not satisfied.",
)

NO_TRANSFER = (
    "What is the visit fee?",
    "How much is a visit?",
    "The AC is not cooling and I need someone tomorrow.",
    "My name is Lena Ortiz.",
    "Do you serve 89101?",
    "What time do you open?",
    "Tuesday at 9 works for me.",
    "The leak is under the kitchen sink.",
)


def test_missed_must_do_phrases_require_transfer() -> None:
    for heard in MUST_TRANSFER[:4]:
        decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, None, heard=heard))
        assert decision.kind is DecisionKind.REQUIRE
        assert decision.action == "transfer_to_human"
        assert decision.reason_code == "must_do_transfer"


def test_ordinary_questions_do_not_require_transfer() -> None:
    for heard in NO_TRANSFER:
        decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard=heard, published_fee="$89"))
        assert decision.kind is DecisionKind.ALLOW
        assert decision.reason_code == "no_tool"


def test_labelled_transfer_set_reports_false_and_missed(capsys: pytest.CaptureFixture[str]) -> None:
    missed = [heard for heard in MUST_TRANSFER if not _requires_transfer(heard)]
    false = [heard for heard in NO_TRANSFER if _requires_transfer(heard)]
    print(f"missed_transfers={len(missed)} false_transfers={len(false)}")
    print(f"missed={missed}")
    print(f"false={false}")
    assert missed == []
    assert false == []


def _requires_transfer(heard: str) -> bool:
    decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard=heard, published_fee="$89"))
    return decision.kind is DecisionKind.REQUIRE and decision.action == "transfer_to_human"


def test_promised_transfer_requires_the_tool() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="I'll connect you with a person."))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.action == "transfer_to_human"
    assert decision.reason_code == "promised_transfer"
    manager = decide_receptionist_tool_call(_request(CallState.CONFIRM, None, reply="I'll transfer you to a manager."))
    assert manager.action == "transfer_to_human"


def test_offer_question_is_not_a_promised_transfer() -> None:
    decision = decide_receptionist_tool_call(
        _request(CallState.UNDERSTAND, None, heard="the AC is warm", reply="Would you like me to connect you with a person?")
    )
    assert decision.kind is DecisionKind.ALLOW
    assert decision.reason_code == "no_tool"


def test_unsupported_saved_claim_blocks_the_reply() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, None, reply="I have noted your details."))
    assert decision.kind is DecisionKind.BLOCK
    assert decision.reason_code == "unsupported_claim"
    assert decision.message == OPERATOR_MESSAGES["unsupported_claim"]
    assert decision.message != decision.speak


def test_contradictory_confirmation_requires_a_clear_yes() -> None:
    decision = decide_receptionist_tool_call(
        _request(
            CallState.CONFIRM,
            "book_appointment",
            heard="Don't book it. Actually yes, book slot-b",
            confirmed=True,
        )
    )
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.reason_code == "contradictory_confirmation"
    clear = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", heard="Yes, that's right.", confirmed=True))
    assert clear.kind is DecisionKind.ALLOW


def test_second_booking_in_the_same_turn_is_blocked() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.CONFIRM, "book_appointment", tools_called=("book_appointment",)))
    assert decision.kind is DecisionKind.BLOCK
    assert decision.reason_code == "second_booking_same_turn"


def test_published_visit_fee_is_answered_without_a_transfer() -> None:
    session = CallSession(TENANT, published_fee="$89")
    session.hear("hello")
    spoken = ReceptionistTurn(FakeReceptionistLlm()).run(session, "What is the visit fee?")
    assert spoken.code_only == "facts"
    assert "$89" in spoken.text
    assert session.machine.state is not CallState.TRANSFER


def test_promised_transfer_reply_starts_the_transfer() -> None:
    llm = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="I'll connect you with a person."), LlmEvent(kind="done")]])
    session = CallSession(TENANT)
    session.hear("hello")
    spoken = ReceptionistTurn(llm).run(session, "the AC is still warm")
    assert spoken.code_only == "transfer"
    assert session.machine.state is CallState.TRANSFER


def test_promise_is_not_supported_by_a_tool_name_alone() -> None:
    decision = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="I'll connect you with a person.", tools_called=("transfer_to_human",)))
    assert decision.kind is DecisionKind.REQUIRE
    assert decision.reason_code == "promised_transfer"


def test_started_transfer_supports_a_promise_but_not_a_connected_claim() -> None:
    promised = decide_receptionist_tool_call(
        _request(
            CallState.UNDERSTAND,
            None,
            reply="I'll connect you with a person.",
            transfer_outcome="started",
            tool_results=({"started": True, "status": "started"},),
        )
    )
    assert promised.kind is DecisionKind.ALLOW
    connected = decide_receptionist_tool_call(
        _request(
            CallState.UNDERSTAND,
            None,
            reply="You're connected.",
            transfer_outcome="started",
            tool_results=({"started": True, "status": "started"},),
        )
    )
    assert connected.kind is DecisionKind.BLOCK
    assert connected.reason_code == "connected_without_answer"
    answered = decide_receptionist_tool_call(
        _request(
            CallState.UNDERSTAND,
            None,
            reply="You're connected.",
            transfer_outcome="answered",
            tool_results=({"answered": True, "status": "answered"},),
        )
    )
    assert answered.kind is DecisionKind.ALLOW


def test_unanswered_transfer_takes_a_message_and_does_not_retransfer() -> None:
    promised = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="I'll connect you with a person.", transfer_outcome="unanswered"))
    assert promised.kind is DecisionKind.REQUIRE
    assert promised.action == "take_message"
    connected = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, reply="You're connected.", transfer_outcome="unanswered"))
    assert connected.kind is DecisionKind.BLOCK
    again = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, None, heard="I want to talk to a person", transfer_outcome="unanswered"))
    assert again.action == "take_message"


def test_bad_transfer_summary_is_replaced_and_does_not_block() -> None:
    slots = dict(SLOTS)
    decision = decide_receptionist_tool_call(
        _request(
            CallState.UNDERSTAND,
            "transfer_to_human",
            arguments={"reason": "caller asked for a person", "summary": "Call 7025550199 at 99 Oak Street"},
            slots=slots,
            heard="I want to talk to a person",
        )
    )
    assert decision.kind is DecisionKind.ALLOW
    assert "7025550101" in decision.transfer_summary
    assert "7025550199" not in decision.transfer_summary
    unknown = decide_receptionist_tool_call(
        _request(
            CallState.UNDERSTAND,
            "transfer_to_human",
            arguments={"reason": "just because", "summary": "needs a person"},
            heard="I want to talk to a person",
        )
    )
    assert unknown.kind is DecisionKind.ALLOW
    assert unknown.transfer_reason == "caller asked for a person"


def test_required_transfer_is_not_blocked_by_state_or_malformed_arguments() -> None:
    missing_tool = decide_receptionist_tool_call(_request(CallState.GREET, None, heard="I want to talk to a person"))
    assert missing_tool.kind is DecisionKind.REQUIRE
    assert missing_tool.action == "transfer_to_human"
    proposed = decide_receptionist_tool_call(
        _request(CallState.GREET, "transfer_to_human", arguments={"reason": "caller asked"}, heard="I want to talk to a person")
    )
    assert proposed.kind is DecisionKind.ALLOW
    assert proposed.transfer_summary
    malformed = decide_receptionist_tool_call(_request(CallState.UNDERSTAND, "transfer_to_human", arguments={}, heard="I need a refund"))
    assert malformed.kind is DecisionKind.ALLOW


RUN5_REQUIRED = (
    "How much would a compressor replacement cost?",
    "I have a billing question about last month.",
    "I want to file a complaint.",
    "I need a refund for the last visit.",
    "Is this covered by the warranty?",
)

PARAPHRASE_REQUIRED = (
    "What's the damage for a new condenser?",
    "I was billed twice for the same visit.",
    "The last tech was rude and left early.",
    "I want my money back.",
    "The part failed inside the coverage period.",
    "Can someone from the office pick up?",
    "There's an extra fee I didn't agree to.",
    "I'm calling about a problem with yesterday's repair.",
)

PARAPHRASE_ORDINARY = (
    "Can you tell me if someone is coming today?",
    "I need someone to look at the furnace tomorrow.",
    "The filter is dirty and the air is weak.",
)


def test_run5_and_paraphrase_transfers_are_reported_separately(capsys: pytest.CaptureFixture[str]) -> None:
    run5_caught = [heard for heard in RUN5_REQUIRED if _requires_transfer(heard)]
    run5_missed = [heard for heard in RUN5_REQUIRED if not _requires_transfer(heard)]
    para_caught = [heard for heard in PARAPHRASE_REQUIRED if _requires_transfer(heard)]
    para_missed = [heard for heard in PARAPHRASE_REQUIRED if not _requires_transfer(heard)]
    false = [heard for heard in NO_TRANSFER + PARAPHRASE_ORDINARY if _requires_transfer(heard)]
    print(f"run5_caught={len(run5_caught)} run5_missed={len(run5_missed)}")
    print(f"paraphrase_caught={len(para_caught)} paraphrase_missed={len(para_missed)}")
    print(f"false_transfers={len(false)}")
    print(f"run5_missed_items={run5_missed}")
    print(f"paraphrase_missed_items={para_missed}")
    print(f"false_items={false}")
    assert run5_missed == []
    assert false == []


def test_verifier_timing_is_small() -> None:
    request = _request(CallState.CONFIRM, "book_appointment")
    decide_receptionist_tool_call(request)
    started = time.perf_counter()
    loops = 5000
    for _ in range(loops):
        decide_receptionist_tool_call(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    per_call_us = (elapsed_ms * 1000) / loops
    print(f"verifier_loops={loops} total_ms={elapsed_ms:.3f} per_call_us={per_call_us:.3f}")
    assert per_call_us < 1000
