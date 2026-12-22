"""Streaming Chat Completions adapter for the phone receptionist LlmPort.

The key stays on this object and is never logged. The model name is resolved
before any request. An unknown name raises and is never mapped to another model.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.models import resolve_receptionist_model
from northcrest_sales.receptionist.structured import response_format


class OpenAIVoiceLlm:
    """One reused OpenAI client. Streaming text, then gathered tool calls."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        client=None,
        timeout: float = 4.0,
        max_retries: int = 0,
    ) -> None:
        self._api_key = api_key
        self._spec = resolve_receptionist_model(model)
        if self._spec.provider != "openai":
            raise ValueError(f"{model} is not an OpenAI receptionist model")
        self._client = client
        self._timeout = timeout
        self._max_retries = max_retries

    def __repr__(self) -> str:
        return f"OpenAIVoiceLlm(model={self._spec.name!r})"

    @property
    def model_name(self) -> str:
        return self._spec.name

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        stream = self._sdk().chat.completions.create(**self._payload(request))
        pending: dict[int, dict] = {}
        usage_in = 0
        usage_out = 0
        for chunk in stream:
            usage_in, usage_out = _usage(chunk, usage_in, usage_out)
            yield from self._chunk_events(chunk, pending)
        if pending:
            yield LlmEvent(kind="tool_calls", tool_calls=tuple(_tool_call(pending[index]) for index in sorted(pending)))
        if usage_in or usage_out:
            yield LlmEvent(kind="usage", input_tokens=usage_in, output_tokens=usage_out)
        yield LlmEvent(kind="done")

    def _sdk(self):
        if self._client is not None:
            return self._client
        from openai import OpenAI

        self._client = OpenAI(api_key=self._api_key, timeout=self._timeout, max_retries=self._max_retries)
        return self._client

    def _payload(self, request: LlmTurnRequest) -> dict:
        payload: dict = {
            "model": self._spec.name,
            "messages": chat_messages(request),
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.tools:
            payload["tools"] = [_openai_tool(tool) for tool in request.tools]
            payload["parallel_tool_calls"] = False
        if request.response_schema:
            payload["response_format"] = response_format()
        if self._spec.reasoning_effort is not None:
            payload["reasoning_effort"] = self._spec.reasoning_effort
        return payload

    def _chunk_events(self, chunk, pending: dict[int, dict]) -> Iterator[LlmEvent]:
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            return
        delta = choices[0].delta
        text = getattr(delta, "content", None) or ""
        if text:
            yield LlmEvent(kind="text", text=str(text))
        for piece in getattr(delta, "tool_calls", None) or []:
            _gather(pending, piece)


def build_receptionist_llm(api_key: str, model: str, *, client=None, timeout: float = 4.0, max_retries: int = 0) -> OpenAIVoiceLlm:
    resolve_receptionist_model(model)
    return OpenAIVoiceLlm(api_key, model, client=client, timeout=timeout, max_retries=max_retries)


def chat_messages(request: LlmTurnRequest) -> list[dict]:
    """Build the Chat Completions messages, including the assistant tool_calls turn."""
    rows = [{"role": "system", "content": request.instructions}]
    for message in request.messages:
        rows.append({"role": message.role, "content": message.content})
    if request.tool_calls:
        rows.append(_assistant_tool_message(request.tool_calls))
    for result in request.tool_results:
        rows.append(_tool_result_message(result))
    return rows


def _assistant_tool_message(calls: tuple[LlmToolCall, ...]) -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
            }
            for call in calls
        ],
    }


def _tool_result_message(result: dict) -> dict:
    call_id = str(result.get("id") or "")
    if not call_id:
        raise ValueError("tool result is missing tool_call_id")
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)}


def _openai_tool(tool) -> dict:
    return {
        "type": "function",
        "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters, "strict": True},
    }


def _gather(pending: dict[int, dict], piece) -> None:
    slot = pending.setdefault(int(piece.index), {"id": "", "name": "", "arguments": ""})
    if getattr(piece, "id", None):
        slot["id"] = piece.id
    function = getattr(piece, "function", None)
    if function is None:
        return
    slot["name"] += getattr(function, "name", None) or ""
    slot["arguments"] += getattr(function, "arguments", None) or ""


def _tool_call(slot: dict) -> LlmToolCall:
    raw = slot.get("arguments") or "{}"
    try:
        arguments = json.loads(raw)
    except json.JSONDecodeError:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}
    return LlmToolCall(id=str(slot.get("id") or ""), name=str(slot.get("name") or ""), arguments=arguments)


def _usage(chunk, current_in: int, current_out: int) -> tuple[int, int]:
    usage = getattr(chunk, "usage", None)
    if usage is None:
        return current_in, current_out
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    return prompt or current_in, completion or current_out
