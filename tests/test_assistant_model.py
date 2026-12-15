"""Model port selection. An empty key never builds a live client call."""

import json

import pytest
from northcrest_adapters.mock_model import MockModelAdapter
from northcrest_adapters.openai_model import OpenAIModelAdapter
from northcrest_api.assistant_wiring import build_model_binding
from northcrest_assistant.schemas import ModelMessage, ModelRequest, StructuredRequest, ToolSpec


def test_empty_key_selects_the_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "   ")
    monkeypatch.setenv("ASSISTANT_MODEL", "gpt-6-luna")
    binding = build_model_binding()
    assert binding.mode == "mock"
    assert binding.model_name == "gpt-6-luna"
    assert isinstance(binding.port, MockModelAdapter)


def test_assistant_model_is_passed_to_the_live_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    monkeypatch.setenv("ASSISTANT_MODEL", "gpt-4.1-mini")
    binding = build_model_binding()
    assert binding.mode == "live"
    assert binding.model_name == "gpt-4.1-mini"
    assert isinstance(binding.port, OpenAIModelAdapter)
    assert binding.port.model_name == "gpt-4.1-mini"
    assert "sk-test-not-used" not in repr(binding.port)


def test_placeholder_model_is_replaced_on_a_live_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    monkeypatch.setenv("ASSISTANT_MODEL", "gpt-6-luna")
    binding = build_model_binding()
    assert binding.mode == "live"
    assert binding.model_name == "gpt-4.1-mini"


def test_mock_reply_uses_fleet_amounts() -> None:
    fleet = {
        "counts": {"leads": 2, "open_jobs": 1, "quotes_waiting": 1, "open_escalations": 0},
        "quotes": [{"id": "quote-1", "title": "Water heater replacement", "status": "needs_review", "total_amount": "6800.00", "needs_review": True}],
        "invoices": [],
    }
    reply = MockModelAdapter().respond(ModelRequest(instructions="data", messages=(ModelMessage("owner", "What should I do?"),), tools=(), fleet=fleet))
    assert reply.model == "mock"
    assert reply.tool_calls == ()
    assert "6800.00" in reply.text
    assert "Open leads: 2." in reply.text
    assert "Quotes waiting for review: 1." in reply.text


class _Responses:
    def __init__(self, response) -> None:
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class _Client:
    def __init__(self, response) -> None:
        self.responses = _Responses(response)


def test_openai_adapter_sends_the_selected_model_and_hides_the_key() -> None:
    content = type("Content", (), {"type": "output_text", "text": "Two open leads."})()
    message = type("Message", (), {"type": "message", "content": [content]})()
    call = type("Call", (), {"type": "function_call", "name": "fleet_counts", "arguments": "{}", "call_id": "call-1"})()
    usage = type("Usage", (), {"input_tokens": 11, "output_tokens": 4})()
    response = type("Response", (), {"output_text": "Two open leads.", "output": [message, call], "usage": usage, "model": "gpt-6-luna"})()
    client = _Client(response)
    adapter = OpenAIModelAdapter(model="gpt-6-luna", api_key="sk-live-secret", reasoning_effort="low", client=client)
    reply = adapter.respond(
        ModelRequest(
            instructions="Fleet data",
            messages=(ModelMessage("owner", "Call me at 7025550142"),),
            tools=(ToolSpec("fleet_counts", "counts", {"type": "object", "properties": {}}),),
            fleet={"counts": {}},
            reasoning_effort="low",
        )
    )
    sent_kwargs = client.responses.kwargs
    assert sent_kwargs is not None
    sent = json.dumps(sent_kwargs)
    assert sent_kwargs["model"] == "gpt-6-luna"
    assert sent_kwargs["store"] is False
    assert sent_kwargs["reasoning"] == {"effort": "low"}
    assert "sk-live-secret" not in sent
    assert "7025550142" not in sent
    assert "[redacted-phone]" in sent
    assert reply.text == "Two open leads."
    assert reply.tool_calls[0].name == "fleet_counts"
    assert reply.input_tokens == 11
    assert reply.failed is False


def test_openai_failure_does_not_return_the_key() -> None:
    client = _Client(RuntimeError("request failed for sk-live-secret"))
    adapter = OpenAIModelAdapter(model="gpt-6-luna", api_key="sk-live-secret", reasoning_effort="low", client=client)
    reply = adapter.respond(ModelRequest(instructions="", messages=(), tools=(), fleet={}))
    assert reply.failed is True
    assert "sk-live-secret" not in reply.text
    assert reply.model == "mock"


def test_structured_output_parses_a_json_object() -> None:
    response = type("Response", (), {"output_text": 'note {"items": [{"subject": "tone"}]} trailing', "output": [], "usage": None, "model": "gpt-6-luna"})()
    adapter = OpenAIModelAdapter(model="gpt-6-luna", api_key="sk-live-secret", reasoning_effort="low", client=_Client(response))
    parsed = adapter.structured(StructuredRequest(instructions="Return JSON", payload={}, schema_name="memories"))
    assert parsed == {"items": [{"subject": "tone"}]}
