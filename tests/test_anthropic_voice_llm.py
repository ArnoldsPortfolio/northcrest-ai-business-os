"""Anthropic receptionist adapter against a fake stream. No live key."""

import pytest
from northcrest_adapters.anthropic_voice_llm import (
    AnthropicAuthError,
    AnthropicConfigError,
    AnthropicVoiceLlm,
    anthropic_payload,
    build_anthropic_llm,
)
from northcrest_ports.voice_cascade import LlmMessage, LlmTool, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.benchmark import main
from northcrest_sales.receptionist.models import resolve_receptionist_model

KEY = "anthropic-test-key-not-real"


class _FakeStream:
    def __init__(self, events: list[dict]) -> None:
        self._events = events
        self.closed = False

    def __iter__(self):
        return iter(self._events)

    def close(self) -> None:
        self.closed = True


class _FakeClient:
    def __init__(self, events: list[dict], *, status: int = 200) -> None:
        self.events = events
        self.status = status
        self.payload: dict | None = None
        self.headers: dict | None = None
        self.stream: _FakeStream | None = None

    def stream_messages(self, payload: dict, headers: dict):
        self.payload = payload
        self.headers = headers
        if self.status in {401, 403}:
            raise AnthropicAuthError("ANTHROPIC_API_KEY was rejected")
        self.stream = _FakeStream(self.events)
        return self.stream


def _text_events(text: str) -> list[dict]:
    return [
        {"type": "message_start", "message": {"usage": {"input_tokens": 11}}},
        {"type": "content_block_start", "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "usage": {"output_tokens": 7}},
        {"type": "message_stop"},
    ]


def test_catalog_ids_and_thinking_settings() -> None:
    haiku = resolve_receptionist_model("claude-haiku-5-5")
    sonnet = resolve_receptionist_model("claude-sonnet-5-5")
    assert haiku.provider == "anthropic"
    assert haiku.thinking == "disabled"
    assert haiku.effort == "medium"
    assert sonnet.thinking == "between_tools"
    assert sonnet.effort == "high"


def test_missing_key_is_a_clear_error(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AnthropicConfigError, match="ANTHROPIC_API_KEY"):
        build_anthropic_llm("claude-haiku-5-5")
    with pytest.raises(AnthropicConfigError):
        AnthropicVoiceLlm("", "claude-haiku-5-5")


def test_repr_does_not_carry_the_key() -> None:
    adapter = AnthropicVoiceLlm(KEY, "claude-haiku-5-5", client=_FakeClient([]))
    assert KEY not in repr(adapter)


def test_haiku_payload_turns_thinking_off_and_omits_sampling() -> None:
    spec = resolve_receptionist_model("claude-haiku-5-5")
    request = LlmTurnRequest(
        instructions="UNDERSTAND",
        messages=(LlmMessage(role="user", content="the AC is warm"),),
        tools=(LlmTool("transfer_to_human", "transfer", {"type": "object", "properties": {}}),),
    )
    payload = anthropic_payload(spec, request)
    assert payload["model"] == "claude-haiku-5-5"
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["output_config"] == {"effort": "medium"}
    assert payload["tools"][0]["input_schema"]["type"] == "object"
    assert "temperature" not in payload
    assert payload["system"] == "UNDERSTAND"


def test_sonnet_payload_uses_between_tools_instead_of_disabled() -> None:
    spec = resolve_receptionist_model("claude-sonnet-5-5")
    request = LlmTurnRequest(instructions="UNDERSTAND", messages=(), tools=())
    payload = anthropic_payload(spec, request)
    assert payload["thinking"] == {"type": "between_tools"}
    assert payload["thinking"]["type"] != "disabled"


def test_stream_yields_text_and_usage() -> None:
    client = _FakeClient(_text_events("No cooling in this heat."))
    adapter = AnthropicVoiceLlm(KEY, "claude-haiku-5-5", client=client)
    events = list(adapter.stream_turn(LlmTurnRequest(instructions="UNDERSTAND", messages=(), tools=())))
    text = "".join(event.text for event in events if event.kind == "text")
    assert text == "No cooling in this heat."
    usage = [event for event in events if event.kind == "usage"][0]
    assert usage.input_tokens == 11
    assert usage.output_tokens == 7
    assert client.headers["anthropic-version"] == "2026-10-21"
    assert KEY not in str(client.payload)


def test_tool_stream_and_follow_up_keep_the_tool_use_id() -> None:
    events = [
        {"type": "message_start", "message": {"usage": {"input_tokens": 9}}},
        {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "toolu_1", "name": "transfer_to_human", "input": {}}},
        {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '{"reason":"quote",'}},
        {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '"summary":"price"}'}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "usage": {"output_tokens": 4}},
    ]
    client = _FakeClient(events)
    adapter = AnthropicVoiceLlm(KEY, "claude-sonnet-5-5", client=client)
    first = list(
        adapter.stream_turn(
            LlmTurnRequest(
                instructions="UNDERSTAND",
                messages=(LlmMessage(role="user", content="I need a price quote"),),
                tools=(LlmTool("transfer_to_human", "transfer", {"type": "object", "properties": {}}),),
            )
        )
    )
    call = [event for event in first if event.kind == "tool_calls"][0].tool_calls[0]
    assert call.id == "toolu_1"
    assert call.arguments["reason"] == "quote"
    follow = LlmTurnRequest(
        instructions="TRANSFER",
        messages=(LlmMessage(role="user", content="I need a price quote"),),
        tools=(),
        tool_calls=(LlmToolCall(id="toolu_1", name="transfer_to_human", arguments=call.arguments),),
        tool_results=({"id": "toolu_1", "ok": True},),
    )
    client.events = _text_events("I'll connect you.")
    list(adapter.stream_turn(follow))
    assistant = client.payload["messages"][-2]
    result = client.payload["messages"][-1]
    assert assistant["role"] == "assistant"
    assert assistant["content"][0]["type"] == "tool_use"
    assert assistant["content"][0]["id"] == "toolu_1"
    assert result["content"][0]["tool_use_id"] == "toolu_1"


def test_cancel_closes_the_open_stream() -> None:
    client = _FakeClient(_text_events("Hello."))
    adapter = AnthropicVoiceLlm(KEY, "claude-haiku-5-5", client=client)
    stream = adapter.stream_turn(LlmTurnRequest(instructions="GREET", messages=(), tools=()))
    next(stream)
    adapter.cancel()
    assert client.stream is not None
    assert client.stream.closed is True


def test_rejected_key_is_a_clear_error() -> None:
    client = _FakeClient([], status=401)
    adapter = AnthropicVoiceLlm(KEY, "claude-haiku-5-5", client=client)
    with pytest.raises(AnthropicAuthError, match="ANTHROPIC_API_KEY"):
        list(adapter.stream_turn(LlmTurnRequest(instructions="GREET", messages=(), tools=())))


def test_fake_benchmark_accepts_claude_models(capsys) -> None:
    assert main(["--fake", "--models", "gpt-5.6-luna,claude-haiku-5-5,claude-sonnet-5-5"]) == 0
    out = capsys.readouterr().out
    assert "claude-haiku-5-5" in out
    assert "claude-sonnet-5-5" in out
    assert "gpt-5.6-luna" in out


def test_live_claude_benchmark_without_key_exits(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        main(["--models", "claude-haiku-5-5"])
