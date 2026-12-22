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


def test_live_owner_message_keeps_phone_and_email() -> None:
    from northcrest_assistant.context import ContextBuilder

    text = "Add a new lead named Riley Chen, phone 702-555-0144, email riley.chen@example.test"
    assert ContextBuilder().owner_message(text) == text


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


def test_a_voice_turn_bills_one_minute_and_the_cap_stops_the_next() -> None:
    from northcrest_assistant.live_turn import ScriptedTokens
    from northcrest_core.pilot import MONTHLY_VOICE_MESSAGE, PilotCapExceeded

    class Ledger:
        def __init__(self) -> None:
            self.minutes = 0
            self.block = False

        def require_tokens(self) -> None:
            return

        def require_voice(self) -> None:
            if self.block:
                raise PilotCapExceeded(MONTHLY_VOICE_MESSAGE)

        def record_voice_minutes(self, minutes: int) -> None:
            self.minutes += minutes

    service, _, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._tokens = ScriptedTokens(("Noted",))
    service._hearing = _Hearing()
    ledger = Ledger()
    service._pilot = ledger
    opened = service.open_thread("owner", "user-1", "text")
    voice = service.voice_session("owner", "user-1", opened["id"], b"clip")
    assert voice["available"] is True
    assert ledger.minutes == 1
    ledger.block = True
    try:
        service.voice_session("owner", "user-1", opened["id"], b"clip")
    except PilotCapExceeded as exc:
        assert str(exc) == MONTHLY_VOICE_MESSAGE
        assert ledger.minutes == 1
        return
    raise AssertionError("a capped voice turn was allowed")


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


def test_chat_runs_a_lookup_mid_answer_and_reports_each_step() -> None:
    from northcrest_assistant.tool_loop import ScriptedToolTokens

    service, threads, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._fleet = FixedFleet()
    call = {"id": "c1", "name": "fleet_counts", "arguments": "{}"}
    script = ScriptedToolTokens([("Let me check. ", call), ("You have open work.",)])
    service._tokens = script
    opened = service.open_thread("owner", "user-1", "text")
    items = list(service.iter_live("owner", "user-1", opened["id"], "How busy are we?", "text"))
    text = "".join(item for item in items if isinstance(item, str))
    steps = [item for item in items if isinstance(item, dict)]
    assert text == "You have open work."
    assert [(step["tool"], step["state"]) for step in steps] == [
        ("reason", "done"),
        ("plan", "done"),
        ("fleet_counts", "active"),
        ("fleet_counts", "done"),
    ]
    assert steps[1]["label"] == "Working through the request"
    assert steps[2]["label"] == "Counting open work"
    tool_turn = script.seen[1][-1]
    assert tool_turn["role"] == "tool" and "counts" in tool_turn["content"]
    assert threads.messages[-1]["body"] == text
    assert service.live_payload()["owner_message_id"] == threads.messages[0]["id"]


def test_chat_never_runs_a_write_tool_and_reports_the_failure() -> None:
    from northcrest_assistant.tool_loop import ScriptedToolTokens

    service, _, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._fleet = FixedFleet()
    call = {"id": "c1", "name": "propose_banned_term", "arguments": '{"term": "x"}'}
    service._tokens = ScriptedToolTokens([(call,), ("Sorry.",)])
    opened = service.open_thread("owner", "user-1", "text")
    items = list(service.iter_live("owner", "user-1", opened["id"], "Ban a word", "text"))
    assert [item["state"] for item in items if isinstance(item, dict)] == ["done", "active", "failed"]


def test_editing_an_owner_message_replaces_it_and_what_followed() -> None:
    import pytest
    from northcrest_assistant.errors import AssistantNotFound
    from northcrest_assistant.live_turn import ScriptedTokens

    service, threads, _ = _service(FixedFleet())
    service._legacy_graph = False
    service._tokens = ScriptedTokens(("One",))
    opened = service.open_thread("owner", "user-1", "text")
    list(service.iter_live("owner", "user-1", opened["id"], "First", "text"))
    list(service.iter_live("owner", "user-1", opened["id"], "Second", "text"))
    second = [row for row in threads.messages if row["role"] == "owner"][1]
    list(service.iter_live("owner", "user-1", opened["id"], "Second, reworded", "text", second["id"]))
    owner_lines = [row["body"] for row in threads.messages if row["role"] == "owner"]
    assert owner_lines == ["First", "Second, reworded"]
    assert [row["role"] for row in threads.messages] == ["owner", "assistant", "owner", "assistant"]
    with pytest.raises(AssistantNotFound):
        list(service.iter_live("owner", "user-1", opened["id"], "x", "text", "missing"))
