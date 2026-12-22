"""Streaming receptionist LLM adapter, turn policy, and fake benchmark harness."""

import pytest
from northcrest_adapters.openai_voice_llm import OpenAIVoiceLlm, build_receptionist_llm
from northcrest_ports.voice_cascade import LlmEvent, LlmMessage, LlmTool, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.benchmark import main, render_table, score_model
from northcrest_sales.receptionist.extract import slots_from_speech
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.models import UnknownReceptionistModel, model_from_env, resolve_receptionist_model
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"


class _Delta:
    def __init__(self, content=None, tool_calls=None) -> None:
        self.content = content
        self.tool_calls = tool_calls


class _Choice:
    def __init__(self, delta) -> None:
        self.delta = delta


class _Chunk:
    def __init__(self, content=None, tool_calls=None) -> None:
        self.choices = [_Choice(_Delta(content, tool_calls))]
        self.usage = None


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

    def create(self, **payload):
        self.payload = payload
        return iter(self.chunks)


class _Chat:
    def __init__(self, chunks) -> None:
        self.completions = _Completions(chunks)


class _Client:
    def __init__(self, chunks) -> None:
        self.chat = _Chat(chunks)


def test_unknown_model_fails_loudly() -> None:
    with pytest.raises(UnknownReceptionistModel, match="Unknown receptionist model"):
        resolve_receptionist_model("gpt-6-luna-mini")
    with pytest.raises(UnknownReceptionistModel):
        resolve_receptionist_model("not-a-model")


def test_assistant_model_is_not_used(monkeypatch) -> None:
    monkeypatch.setenv("ASSISTANT_MODEL", "gpt-4.1-mini")
    monkeypatch.delenv("RECEPTIONIST_MODEL", raising=False)
    with pytest.raises(UnknownReceptionistModel, match="RECEPTIONIST_MODEL"):
        model_from_env()


def test_placeholder_is_not_silently_mapped() -> None:
    with pytest.raises(UnknownReceptionistModel):
        resolve_receptionist_model("gpt-4.1")


def test_allowed_models_include_the_benchmark_pair_and_gpt_6_luna() -> None:
    assert resolve_receptionist_model("gpt-5.6-luna").reasoning_effort == "none"
    assert resolve_receptionist_model("gpt-4.1-mini").reasoning_effort is None
    assert resolve_receptionist_model("gpt-6-luna").reasoning_effort == "none"


def test_adapter_streams_text_and_sends_only_given_tools() -> None:
    client = _Client([_Chunk("No cooling "), _Chunk("in this heat.")])
    adapter = OpenAIVoiceLlm("sk-test", "gpt-5.6-luna", client=client)
    request = LlmTurnRequest(
        instructions="UNDERSTAND only",
        messages=(LlmMessage(role="user", content="the AC is warm"),),
        tools=(LlmTool(name="search_knowledge", description="faq", parameters={"type": "object", "properties": {}}),),
    )
    events = list(adapter.stream_turn(request))
    text = "".join(event.text for event in events if event.kind == "text")
    assert text == "No cooling in this heat."
    payload = client.chat.completions.payload
    assert payload["model"] == "gpt-5.6-luna"
    assert payload["stream"] is True
    assert payload["reasoning_effort"] == "none"
    assert payload["messages"][0]["content"] == "UNDERSTAND only"
    assert payload["tools"][0]["function"]["name"] == "search_knowledge"
    assert "sk-test" not in repr(adapter)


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
    assert "reasoning_effort" not in adapter._payload(  # noqa: SLF001
        LlmTurnRequest(instructions="x", messages=(), tools=())
    )


def test_turn_sends_only_current_state_and_one_follow_up() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT)
    session.hear("hello")
    llm.script = [
        [
            LlmEvent(
                kind="tool_calls",
                tool_calls=(LlmToolCall(id="c1", name="search_knowledge", arguments={"query": "hours"}),),
            ),
            LlmEvent(kind="done"),
        ],
        [LlmEvent(kind="text", text="We open at eight. What else can I help with?"), LlmEvent(kind="done")],
    ]
    spoken = ReceptionistTurn(llm).run(session, "what are your hours?")
    assert len(llm.requests) == 2
    assert llm.requests[0].instructions == session.machine.spec().instructions
    assert {tool.name for tool in llm.requests[0].tools} == {"search_knowledge"}
    assert llm.requests[1].tool_results
    assert spoken.timing.model_calls == 2
    assert "eight" in spoken.text


def test_turn_skips_the_model_on_emergency() -> None:
    llm = FakeReceptionistLlm()
    session = CallSession(TENANT)
    spoken = ReceptionistTurn(llm).run(session, "I smell gas")
    assert llm.requests == []
    assert "911" in spoken.text


def test_slots_from_speech_reads_name_phone_zip_and_trade() -> None:
    found = slots_from_speech("This is Lena Ortiz, 7025550148, 18 Pine Street, 89101, the AC is warm")
    assert found["caller_name"] == "Lena Ortiz"
    assert found["callback_phone"].endswith("7025550148")
    assert found["zip_or_area"] == "89101"
    assert found["trade"] == "hvac"
    assert "18 Pine Street" in found["street_address"]


def test_fake_benchmark_writes_a_results_table(capsys) -> None:
    assert main(["--fake", "--models", "gpt-5.6-luna,gpt-4.1-mini,gpt-6-luna"]) == 0
    out = capsys.readouterr().out
    assert "seq TTFT p50/p95" in out
    assert "Fake model only" in out
    assert "gpt-5.6-luna" in out
    assert "gpt-6-luna" in out


def test_live_benchmark_without_key_exits(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        main(["--models", "gpt-5.6-luna"])


def test_score_model_covers_emergency_and_slots() -> None:
    score = score_model(lambda: FakeReceptionistLlm(), "fake")
    assert score.sequential.emergency_total >= 1
    assert score.sequential.emergency_hits == score.sequential.emergency_total
    assert score.sequential.slot_total >= 1
    table = render_table([score], fake=True)
    assert "emergency" in table
