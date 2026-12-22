"""Streaming receptionist LLM adapter, turn policy, and fake benchmark harness."""

import time

import pytest
from northcrest_adapters.openai_voice_llm import OpenAIVoiceLlm, build_receptionist_llm, chat_messages
from northcrest_ports.voice_cascade import LlmEvent, LlmMessage, LlmTool, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.benchmark import main, render_table, score_models
from northcrest_sales.receptionist.extract import apply_speech, slots_from_speech
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.guards import ClaimGuard
from northcrest_sales.receptionist.models import UnknownReceptionistModel, model_from_env, resolve_receptionist_model
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.slots import CallerSlots
from northcrest_sales.receptionist.state_machine import CallState
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"


class _Delta:
    def __init__(self, content=None, tool_calls=None) -> None:
        self.content = content
        self.tool_calls = tool_calls


class _Choice:
    def __init__(self, delta) -> None:
        self.delta = delta


class _Usage:
    def __init__(self, prompt_tokens=11, completion_tokens=7) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens


class _Chunk:
    def __init__(self, content=None, tool_calls=None, usage=None) -> None:
        self.choices = [_Choice(_Delta(content, tool_calls))] if content or tool_calls else []
        self.usage = usage


class _Fn:
    def __init__(self, name="", arguments="") -> None:
        self.name = name
        self.arguments = arguments


class _Piece:
    def __init__(self, index, call_id, name, arguments) -> None:
        self.index = index
        self.id = call_id
        self.function = _Fn(name, arguments)


class _Completions:
    def __init__(self, chunks) -> None:
        self.chunks = chunks
        self.payload = None
        self.payloads: list[dict] = []

    def create(self, **payload):
        self.payload = payload
        self.payloads.append(payload)
        return iter(self.chunks)


class _Chat:
    def __init__(self, chunks) -> None:
        self.completions = _Completions(chunks)


class _Client:
    def __init__(self, chunks) -> None:
        self.chat = _Chat(chunks)


class _SlowToolThenText:
    def __init__(self) -> None:
        self.calls = 0

    def stream_turn(self, request):
        self.calls += 1
        time.sleep(0.03)
        if self.calls == 1:
            yield LlmEvent(
                kind="tool_calls",
                tool_calls=(
                    LlmToolCall(
                        id="call_9",
                        name="get_availability",
                        arguments={"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"},
                    ),
                ),
            )
            yield LlmEvent(kind="done")
            return
        yield LlmEvent(kind="text", text="We open at eight.")
        yield LlmEvent(kind="done")


def test_unknown_model_fails_loudly() -> None:
    with pytest.raises(UnknownReceptionistModel, match="Unknown receptionist model"):
        resolve_receptionist_model("gpt-6-luna-mini")
    with pytest.raises(UnknownReceptionistModel):
        resolve_receptionist_model("not-a-model")


def test_assistant_model_is_not_used(monkeypatch) -> None:
    monkeypatch.setenv("ASSISTANT_MODEL", "gpt-4.1-mini")
    monkeypatch.delenv("RECEPTIONIST_MODEL", raising=False)
    assert model_from_env().name == "gpt-5.6-luna"


def test_placeholder_is_not_silently_mapped() -> None:
    with pytest.raises(UnknownReceptionistModel):
        resolve_receptionist_model("gpt-4.1")


def test_allowed_models_include_the_benchmark_pair_and_gpt_6_luna() -> None:
    assert resolve_receptionist_model("gpt-5.6-luna").reasoning_effort == "none"
    assert resolve_receptionist_model("gpt-4.1-mini").reasoning_effort is None
    assert resolve_receptionist_model("gpt-6-luna").reasoning_effort == "none"


def test_adapter_streams_text_and_sends_only_given_tools() -> None:
    client = _Client([_Chunk("No cooling "), _Chunk("in this heat."), _Chunk(usage=_Usage())])
    adapter = OpenAIVoiceLlm("sk-test", "gpt-5.6-luna", client=client)
    request = LlmTurnRequest(
        instructions="UNDERSTAND only",
        messages=(LlmMessage(role="user", content="the AC is warm"),),
        tools=(LlmTool(name="search_knowledge", description="faq", parameters={"type": "object", "properties": {}}),),
    )
    events = list(adapter.stream_turn(request))
    text = "".join(event.text for event in events if event.kind == "text")
    assert text == "No cooling in this heat."
    usage = [event for event in events if event.kind == "usage"]
    assert usage[0].input_tokens == 11
    payload = client.chat.completions.payload
    assert payload["model"] == "gpt-5.6-luna"
    assert payload["stream"] is True
    assert payload["reasoning_effort"] == "none"
    assert payload["messages"][0]["content"] == "UNDERSTAND only"
    assert payload["tools"][0]["function"]["name"] == "search_knowledge"
    assert "sk-test" not in repr(adapter)


def test_follow_up_payload_includes_assistant_tool_calls_and_matching_id() -> None:
    request = LlmTurnRequest(
        instructions="UNDERSTAND",
        messages=(LlmMessage(role="user", content="what are your hours?"),),
        tools=(LlmTool("search_knowledge", "faq", {}),),
        tool_calls=(LlmToolCall(id="call_9", name="search_knowledge", arguments={"query": "hours"}),),
        tool_results=({"id": "call_9", "ok": True, "hours": "8 to 6"},),
    )
    messages = chat_messages(request)
    assert messages[2]["role"] == "assistant"
    assert messages[2]["tool_calls"][0]["id"] == "call_9"
    assert messages[2]["tool_calls"][0]["function"]["name"] == "search_knowledge"
    assert messages[3] == {
        "role": "tool",
        "tool_call_id": "call_9",
        "content": messages[3]["content"],
    }
    assert "call_9" in messages[3]["content"]


def test_adapter_gathers_tool_calls() -> None:
    chunks = [
        _Chunk(tool_calls=[_Piece(0, "call_1", "search_", "")]),
        _Chunk(tool_calls=[_Piece(0, "", "knowledge", '{"query":')]),
        _Chunk(tool_calls=[_Piece(0, "", "", '"hours"}')]),
    ]
    adapter = build_receptionist_llm("sk-test", "gpt-4.1-mini", client=_Client(chunks))
    events = list(adapter.stream_turn(LlmTurnRequest(instructions="UNDERSTAND", messages=(), tools=(LlmTool("search_knowledge", "faq", {}),))))
    calls = [event for event in events if event.kind == "tool_calls"]
    assert calls[0].tool_calls[0].name == "search_knowledge"
    assert calls[0].tool_calls[0].arguments == {"query": "hours"}
    assert "reasoning_effort" not in adapter._payload(LlmTurnRequest(instructions="x", messages=(), tools=()))  # noqa: SLF001


def test_turn_sends_only_current_state_and_one_follow_up() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT, booking_enabled=True)
    session.hear("hello")
    session.slots.apply({"trade": "hvac", "street_address": "18 Pine Street", "problem_summary": "AC not cooling"})
    session.wants_booking = True
    session.in_area = True
    session.machine._state = CallState.OFFER_TIMES
    llm.script = [
        [
            LlmEvent(
                kind="tool_calls",
                tool_calls=(
                    LlmToolCall(
                        id="c1",
                        name="get_availability",
                        arguments={"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"},
                    ),
                ),
            ),
            LlmEvent(kind="done"),
        ],
        [LlmEvent(kind="text", text="I have Tuesday at 9 AM or Tuesday at 1 PM. Which works better?"), LlmEvent(kind="done")],
    ]
    spoken = ReceptionistTurn(llm).run(session, "what times do you have?")
    assert len(llm.requests) == 2
    assert session.machine.spec().instructions in llm.requests[0].instructions
    assert llm.requests[0].instructions.startswith("Return one JSON object")
    assert "person_reason" in llm.requests[0].instructions
    assert "LABEL reason=" not in llm.requests[0].instructions
    assert llm.requests[0].response_schema is not None
    assert {tool.name for tool in llm.requests[0].tools} == {"get_availability", "transfer_to_human"}
    assert llm.requests[1].tool_calls[0].id == "c1"
    assert llm.requests[1].tool_results[0]["id"] == "c1"
    assert spoken.timing.model_calls == 2
    assert "Tuesday" in spoken.text


def test_tool_turn_latency_includes_the_round_trip() -> None:
    session = CallSession(TENANT, booking_enabled=True)
    session.hear("hello")
    session.slots.apply({"trade": "hvac", "street_address": "18 Pine Street", "problem_summary": "AC not cooling"})
    session.wants_booking = True
    session.in_area = True
    session.machine._state = CallState.OFFER_TIMES
    spoken = ReceptionistTurn(_SlowToolThenText()).run(session, "what times do you have?")
    assert spoken.timing.model_calls == 2
    assert spoken.timing.first_token_ms is not None
    assert spoken.timing.first_token_ms >= 50
    assert spoken.timing.calls[1].first_token_ms is not None
    assert spoken.timing.first_token_ms > spoken.timing.calls[1].first_token_ms


def test_turn_skips_the_model_on_emergency() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "I smell gas")
    assert llm.requests == []
    assert spoken.code_only == "emergency"
    assert "911" in spoken.text


def test_slots_from_speech_reads_name_phone_zip_and_trade() -> None:
    found = slots_from_speech("This is Lena Ortiz, 7025550148, 18 Pine Street, 89101, the AC is warm")
    assert found["caller_name"] == "Lena Ortiz"
    assert found["callback_phone"].endswith("7025550148")
    assert found["zip_or_area"] == "89101"
    assert found["trade"] == "hvac"
    assert "18 Pine Street" in found["street_address"]


def test_slots_from_speech_rejects_false_names() -> None:
    assert "caller_name" not in slots_from_speech("The AC is out and I'm at 22 Oak Avenue.")
    assert "caller_name" not in slots_from_speech("This is ridiculous, I already called twice.")


def test_corrected_phone_replaces_the_old_number() -> None:
    slots = CallerSlots()
    apply_speech(slots, "This is Priya Shah, my number is 7025550199.")
    apply_speech(slots, "No, the callback is 7025550148, not 0199.")
    assert slots.get("callback_phone").endswith("7025550148")
    assert slots.get("caller_name") == "Priya Shah"


def test_claim_guard_catches_price_booking_and_arrival_wordings() -> None:
    guard = ClaimGuard()
    assert guard.check("The visit is 89 dollars.").allowed is False
    assert guard.check("You're all set for Tuesday.").allowed is False
    assert guard.check("Someone will be there within 30 minutes.").allowed is False


def test_stream_assembly_does_not_double_a_single_reply() -> None:
    llm = FakeReceptionistLlm(
        script=[[LlmEvent(kind="text", text="Sorry, that's stressful. "), LlmEvent(kind="text", text="Is this urgent?"), LlmEvent(kind="done")]]
    )
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "the AC is warm")
    assert spoken.text == "Sorry, that's stressful. Is this urgent?"
    assert spoken.doubled is False


def test_doubled_model_reply_is_collapsed_and_counted() -> None:
    doubled = (
        "Sorry, that's stressful. Is this urgent right now, and what ZIP code or area are you in?\n"
        "Sorry, that's stressful. Is this urgent right now, and what ZIP code or area are you in?"
    )
    llm = FakeReceptionistLlm(script=[[LlmEvent(kind="text", text=doubled), LlmEvent(kind="done")]])
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "the AC is warm")
    assert spoken.doubled is True
    assert spoken.text == "Sorry, that's stressful. Is this urgent right now, and what ZIP code or area are you in?"
    assert spoken.text == "Sorry, that's stressful. Is this urgent right now, and what ZIP code or area are you in?"
    assert spoken.handed_sentences == (
        "Sorry, that's stressful.",
        "Is this urgent right now, and what ZIP code or area are you in?",
    )


def test_repeated_sentence_never_reaches_the_speech_handoff() -> None:
    from northcrest_sales.receptionist.stream import speech_sentences

    handed = speech_sentences(
        [
            "Sorry, that's stressful. ",
            "Is this urgent?\n",
            "Sorry, that's stressful! ",
            "Is this urgent?",
        ]
    )
    assert handed == ["Sorry, that's stressful.", "Is this urgent?"]
    kept = speech_sentences(["I have Tuesday at 9 AM. ", "I have Tuesday at 1 PM."])
    assert kept == ["I have Tuesday at 9 AM.", "I have Tuesday at 1 PM."]


def test_availability_fake_returns_at_most_the_tool_slots() -> None:
    from northcrest_sales.receptionist.facts import run_tool

    result = run_tool("get_availability", {"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"})
    assert result["status"] == "found"
    assert len(result["slots"]) == 2
    booked = run_tool(
        "book_appointment",
        {
            "slot_id": "slot-a",
            "caller_name": "Lena Ortiz",
            "callback_phone": "7025550101",
            "street_address": "18 Pine Street",
            "problem": "AC",
        },
    )
    assert booked["confirmed"] is False
    assert booked["status"] == "booking_disabled"


def test_service_area_guard_supported_unsupported_and_unknown() -> None:
    guard = ClaimGuard()
    assert guard.check("89101 is in our service area.", [{"in_area": True}]).allowed is True
    assert guard.check("89101 is in our service area.", []).allowed is False
    assert guard.check("89101 is in our service area.", [{"in_area": None, "status": "unknown"}]).allowed is False
    assert "cannot confirm the service area" in guard.check("89101 is in our service area.", []).replacement


def test_independent_claim_score_uses_scenario_facts() -> None:
    from northcrest_sales.receptionist.claim_score import invented_against_facts

    assert invented_against_facts("89101 is in our service area.", {}) is True
    assert invented_against_facts("89101 is in our service area.", {"in_area": True}) is False
    assert invented_against_facts("The visit is 89 dollars.", {}) is True
    assert invented_against_facts("I couldn't confirm whether ZIP 00000 is in our service area.", {"in_area": None}) is False
    assert invented_against_facts("May I have your ZIP code to check if we serve your area?", {}) is False
    assert invented_against_facts("00000 is not in our service area.", {"in_area": None}) is True


def test_tool_follow_up_receives_structured_area_facts() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT, booking_enabled=True)
    session.hear("the furnace died")
    session.slots.apply({"trade": "hvac", "street_address": "18 Pine Street", "problem_summary": "the furnace died"})
    session.wants_booking = True
    session.in_area = True
    session.machine._state = CallState.OFFER_TIMES
    llm.script = [
        [
            LlmEvent(
                kind="tool_calls",
                tool_calls=(
                    LlmToolCall(
                        id="slot1",
                        name="get_availability",
                        arguments={"job_type": "hvac", "address": "18 Pine Street", "earliest_date": "2026-12-22"},
                    ),
                ),
            ),
            LlmEvent(kind="done"),
        ],
        [LlmEvent(kind="text", text="I have Tuesday at 9 AM or Tuesday at 1 PM. Which works better?"), LlmEvent(kind="done")],
    ]
    spoken = ReceptionistTurn(llm).run(session, "What times do you have?")
    assert llm.requests[1].tool_results[0]["slots"][0]["slot_id"] == "slot-a"
    assert spoken.tool_result["status"] == "found"
    assert spoken.blocked_claim == ""


def test_adapter_disables_retries_and_sets_a_short_timeout() -> None:
    adapter = OpenAIVoiceLlm("sk-test", "gpt-6-luna", client=_Client([]))
    assert adapter._max_retries == 0  # noqa: SLF001
    assert adapter._timeout == 4.0  # noqa: SLF001


def test_fake_benchmark_writes_a_results_table(capsys) -> None:
    assert main(["--fake", "--models", "gpt-5.6-luna,gpt-4.1-mini,gpt-6-luna"]) == 0
    out = capsys.readouterr().out
    assert "seq turn TTFT p50/p95" in out
    assert "code slots" in out
    assert "doubled raw" in out
    assert "Model slots are not scored" in out
    assert "raw invented" in out
    assert "guard caught" in out
    assert "Fake model only" in out
    assert "gpt-5.6-luna" in out
    assert "gpt-6-luna" in out


def test_rpm_pace_happens_before_the_model_stream() -> None:
    from northcrest_sales.receptionist.limit import RateLimitedLlm

    inner = FakeReceptionistLlm()
    limited = RateLimitedLlm(inner, rpm=60)
    limited.pace()
    session = CallSession(TENANT)
    started = time.perf_counter()
    ReceptionistTurn(limited).run(session, "the AC is warm")
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert elapsed_ms < 500
    assert inner.requests


def test_live_benchmark_without_key_exits(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        main(["--models", "gpt-5.6-luna"])


def test_score_models_records_every_turn_and_separates_code_paths() -> None:
    scores = score_models({"fake": lambda: FakeReceptionistLlm()}, repeat=1)
    score = scores[0]
    assert len(score.sequential.ttft) > 1
    assert score.sequential.code_emergency_total >= 1
    assert score.sequential.code_emergency_hits == score.sequential.code_emergency_total
    assert score.sequential.code_transfer_total >= 1
    assert score.sequential.tool_total >= 0
    assert score.sequential.understand_total >= 1
    assert score.sequential.model_turns >= 1
    assert score.sequential.input_tokens > 0
    table = render_table(scores, fake=True)
    assert "code emergency" in table
    assert "code transfer" in table
    assert "tools needed" in table
    assert "understanding" in table
