"""Chat turns against in-memory ports. Amounts come from the fleet snapshot."""

from northcrest_adapters.mock_model import MockModelAdapter
from northcrest_assistant.clock import SystemClock
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.schemas import ModelReply, ToolCall
from northcrest_assistant.service import AssistantService
from northcrest_assistant.tools import ToolRunner

from assistant_fakes import FixedFleet, MemorySuggestions, MemoryThreads, waiting_quote_fleet


def _service(fleet, model=None):
    threads = MemoryThreads()
    suggestions = MemorySuggestions()
    chosen = model or MockModelAdapter()
    tools = ToolRunner(fleet, SystemClock())
    graph = AssistantGraph(model=chosen, fleet=fleet, threads=threads, suggestions=suggestions, tools=tools)
    service = AssistantService(
        graph=graph,
        threads=threads,
        suggestions=suggestions,
        mode="mock",
        model_name="gpt-6-luna",
        voice_mode="push_to_talk",
        legacy_graph=True,
    )
    return service, threads, suggestions


def test_mock_turn_is_grounded_and_shows_the_quote() -> None:
    service, threads, suggestions = _service(waiting_quote_fleet())
    opened = service.open_thread("owner", "user-1", "text")
    result = service.send("owner", "user-1", opened["id"], "What needs me?", "text")
    assert "6800.00" in result["reply"]["body"]
    assert "Open leads: 2." in result["reply"]["body"]
    assert result["mode"] == "mock"
    assert result["memories_proposed"] == []
    assert result["suggestions"][0]["title"] == "Review quote waiting for approval"
    assert result["suggestions"][0]["money_impact_amount"] == "6800.00"
    assert result["suggestions"][0]["gate_kind"] == "human_interrupt"
    assert len(suggestions.rows) == 1
    owner = [row for row in threads.messages if row["role"] == "owner"]
    assert owner[0]["body"] == "What needs me?"


def test_same_quote_is_not_suggested_twice() -> None:
    service, _, suggestions = _service(waiting_quote_fleet())
    opened = service.open_thread("owner", "user-1", "text")
    service.send("owner", "user-1", opened["id"], "First", "text")
    again = service.send("owner", "user-1", opened["id"], "Second", "text")
    assert len(suggestions.rows) == 1
    assert again["suggestions"][0]["id"] == "sug-1"


def test_empty_fleet_returns_an_unsaved_fallback() -> None:
    service, _, suggestions = _service(FixedFleet())
    opened = service.open_thread("owner", "user-1", "text")
    result = service.send("owner", "user-1", opened["id"], "Anything open?", "text")
    assert result["suggestions"][0]["title"] == "Nothing needs you right now"
    assert suggestions.rows == []


def test_technician_can_chat() -> None:
    service, _, _ = _service(FixedFleet())
    assert service.open_thread("technician", "user-2", "text")["id"]


def test_unknown_role_cannot_chat() -> None:
    service, _, _ = _service(FixedFleet())
    try:
        service.open_thread("customer", "user-2", "text")
    except AssistantForbidden as exc:
        assert "not available" in str(exc)
        return
    raise AssertionError("unknown role was allowed to open a thread")


def test_phone_numbers_are_redacted_before_they_are_stored() -> None:
    service, threads, _ = _service(FixedFleet())
    opened = service.open_thread("owner", "user-1", "text")
    service.send("owner", "user-1", opened["id"], "Call 7025550142 about the job", "text")
    owner = next(row for row in threads.messages if row["role"] == "owner")
    assert "7025550142" not in owner["body"]
    assert "[redacted-phone]" in owner["body"]


class _ScriptedModel:
    def __init__(self) -> None:
        self.requests = []

    def respond(self, request):
        self.requests.append(request)
        if len(self.requests) == 1:
            return ModelReply("", (ToolCall("fleet_counts", {}, "call-1"),), "script", 2, 1)
        waiting = request.fleet["counts"]["quotes_waiting"]
        return ModelReply(f"Quotes waiting: {waiting}. Tool results: {len(request.tool_results)}.", (), "script", 3, 2)

    def structured(self, request):
        _ = request
        return {}


def test_tool_loop_reads_the_fleet_and_stops() -> None:
    model = _ScriptedModel()
    service, threads, _ = _service(waiting_quote_fleet(), model)
    opened = service.open_thread("owner", "user-1", "text")
    result = service.send("owner", "user-1", opened["id"], "Look up the quotes", "text")
    assert result["reply"]["body"] == "Quotes waiting: 1. Tool results: 1."
    assert result["reply"]["model"] == "script"
    assert len(model.requests) == 2
    tools = [row for row in threads.messages if row["role"] == "tool"]
    assert len(tools) == 1


class _LoopModel:
    def respond(self, request):
        _ = request
        return ModelReply("", (ToolCall("fleet_counts", {}, "again"),), "script", 1, 1)

    def structured(self, request):
        _ = request
        return {}


def test_tool_loop_stops_at_six_calls() -> None:
    service, threads, _ = _service(waiting_quote_fleet(), _LoopModel())
    opened = service.open_thread("owner", "user-1", "text")
    result = service.send("owner", "user-1", opened["id"], "Keep looking", "text")
    tools = [row for row in threads.messages if row["role"] == "tool"]
    assert len(tools) == 6
    assert "Open leads: 2." in result["reply"]["body"]


def test_default_chat_uses_the_harness_and_keeps_history() -> None:
    from northcrest_assistant.live_turn import ScriptedTokens

    service, threads, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._tokens = ScriptedTokens(("Hello", " there"))
    opened = service.open_thread("owner", "user-1", "text")
    result = service.send("owner", "user-1", opened["id"], "What needs me?", "text", session_tenant_id="tenant-1")
    assert result["brain"] == "harness"
    assert result["reply"]["body"] == "Hello there"
    assert result["chunks"] == ["Hello", " there"]
    roles = [row["role"] for row in threads.messages]
    assert roles == ["owner", "assistant"]
    other = service.open_thread("dispatcher", "user-9", "text")
    service.send("dispatcher", "user-9", other["id"], "Separate desk", "text", session_tenant_id="tenant-1")
    first = service.thread("owner", "user-1", opened["id"])
    assert [item["body"] for item in first["messages"] if item["role"] == "owner"] == ["What needs me?"]


class _Heard:
    def __init__(self, text: str) -> None:
        self.text = text
        self.mocked = False


class _Hearing:
    def transcribe(self, audio: bytes):
        _ = audio
        return _Heard("Tuesday works")


def test_text_and_voice_share_one_thread() -> None:
    from northcrest_assistant.live_turn import ScriptedTokens

    service, threads, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._tokens = ScriptedTokens(("Noted",))
    service._hearing = _Hearing()
    opened = service.open_thread("owner", "user-1", "text")
    service.send("owner", "user-1", opened["id"], "What needs me?", "text", session_tenant_id="tenant-1")
    voice = service.voice_session("owner", "user-1", opened["id"], b"clip")
    assert voice["available"] is True
    assert voice["transcript"][1]["text"] == "Noted"
    detail = service.thread("owner", "user-1", opened["id"])
    roles = [item["role"] for item in detail["messages"]]
    assert roles == ["owner", "assistant", "owner", "assistant"]
    assert threads.messages[2]["modality"] == "voice"
    try:
        service.thread("dispatcher", "user-9", opened["id"])
    except AssistantNotFound:
        return
    raise AssertionError("another user read the conversation")


def test_voice_without_a_key_does_not_invent_a_transcript() -> None:
    service, _, _ = _service(FixedFleet())
    service._legacy_graph = False
    opened = service.open_thread("owner", "user-1", "text")
    voice = service.voice_session("owner", "user-1", opened["id"], b"")
    assert voice["available"] is False
    assert "type instead" in voice["message"]
    assert voice["transcript"] == []


def test_status_names_the_model_and_not_a_key() -> None:
    service, _, _ = _service(FixedFleet())
    status = service.status("dispatcher")
    assert status["assistant_name"] == "Personal Assistant Agent"
    assert status["mode"] == "mock"
    assert status["model"] == "gpt-6-luna"
    assert status["voice_mode"] == "push_to_talk"
    assert "sk-" not in str(status)
