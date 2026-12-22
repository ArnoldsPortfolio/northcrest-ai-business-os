"""Streaming Anthropic Messages adapter for the phone receptionist LlmPort.

The key is read from ANTHROPIC_API_KEY and is never logged. Model ids and
thinking settings come from the receptionist catalog.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

from northcrest_ports.voice_cascade import LlmEvent, LlmToolCall, LlmTurnRequest
from northcrest_sales.receptionist.models import resolve_receptionist_model
from northcrest_sales.receptionist.structured import reply_schema

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
MAX_TOKENS = 400


class AnthropicConfigError(ValueError):
    """ANTHROPIC_API_KEY is missing."""


class AnthropicAuthError(RuntimeError):
    """ANTHROPIC_API_KEY was rejected."""


class AnthropicVoiceLlm:
    """One streaming Messages call. cancel() closes the open stream."""

    def __init__(self, api_key: str, model: str, *, client=None, timeout: float = 4.0) -> None:
        cleaned = str(api_key or "").strip()
        if not cleaned:
            raise AnthropicConfigError("ANTHROPIC_API_KEY is not set")
        self._api_key = cleaned
        self._spec = resolve_receptionist_model(model)
        if self._spec.provider != "anthropic":
            raise ValueError(f"{model} is not an Anthropic receptionist model")
        self._client = client
        self._timeout = timeout
        self._stream = None
        self._cancelled = False
        self._last_blocks: list[dict] = []

    def __repr__(self) -> str:
        return f"AnthropicVoiceLlm(model={self._spec.name!r})"

    def cancel(self) -> None:
        self._cancelled = True
        stream = self._stream
        self._stream = None
        if stream is not None:
            stream.close()

    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]:
        self._cancelled = False
        payload = anthropic_payload(self._spec, request, self._last_blocks)
        stream = self._open(payload)
        self._stream = stream
        state = _StreamState()
        try:
            yield from self._read_stream(stream, state)
        finally:
            self._release(stream)
        if self._cancelled:
            return
        self._last_blocks = state.blocks
        yield from state.finish()

    def _read_stream(self, stream, state: "_StreamState") -> Iterator[LlmEvent]:
        for event in stream:
            if self._cancelled:
                return
            yield from state.take(event)

    def _release(self, stream) -> None:
        if self._stream is stream:
            stream.close()
            self._stream = None

    def _open(self, payload: dict):
        if self._client is not None:
            return self._client.stream_messages(payload, self._headers())
        return _HttpxStream(self._api_key, payload, self._timeout)

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }


def build_anthropic_llm(model: str, *, client=None, timeout: float = 4.0) -> AnthropicVoiceLlm:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise AnthropicConfigError("ANTHROPIC_API_KEY is not set")
    return AnthropicVoiceLlm(key, model, client=client, timeout=timeout)


def anthropic_payload(spec, request: LlmTurnRequest, prior_blocks: list[dict] | None = None) -> dict:
    payload = {
        "model": spec.name,
        "max_tokens": MAX_TOKENS,
        "stream": True,
        "system": request.instructions,
        "messages": anthropic_messages(request, prior_blocks or []),
        "thinking": {"type": spec.thinking},
        "output_config": {"effort": spec.effort},
    }
    if request.tools:
        payload["tools"] = [_anthropic_tool(tool) for tool in request.tools]
    if request.response_schema:
        payload["output_config"] = {**payload["output_config"], "format": {"type": "json_schema", "schema": reply_schema()}}
    return payload


def anthropic_messages(request: LlmTurnRequest, prior_blocks: list[dict]) -> list[dict]:
    rows = [{"role": message.role, "content": message.content} for message in request.messages if message.role in {"user", "assistant"}]
    if not request.tool_calls:
        return rows
    blocks = prior_blocks or [_tool_use_block(call) for call in request.tool_calls]
    rows.append({"role": "assistant", "content": blocks})
    rows.append({"role": "user", "content": [_tool_result_block(result) for result in request.tool_results]})
    return rows


class _StreamState:
    def __init__(self) -> None:
        self.blocks: list[dict] = []
        self.tool: dict | None = None
        self.usage_in = 0
        self.usage_out = 0

    def take(self, event: dict) -> Iterator[LlmEvent]:
        kind = event.get("type")
        if kind == "message_start":
            self.usage_in = int(((event.get("message") or {}).get("usage") or {}).get("input_tokens") or 0)
            return
        if kind == "content_block_start":
            self._start(dict(event.get("content_block") or {}))
            return
        if kind == "content_block_delta":
            yield from _delta_events(event.get("delta") or {}, self.tool, self.blocks)
            return
        if kind == "message_delta":
            self.usage_out = int((event.get("usage") or {}).get("output_tokens") or self.usage_out)

    def finish(self) -> Iterator[LlmEvent]:
        if self.tool is not None:
            yield LlmEvent(kind="tool_calls", tool_calls=(_tool_call(self.tool),))
        if self.usage_in or self.usage_out:
            yield LlmEvent(kind="usage", input_tokens=self.usage_in, output_tokens=self.usage_out)
        yield LlmEvent(kind="done")

    def _start(self, block: dict) -> None:
        self.blocks.append(block)
        if block.get("type") == "tool_use":
            self.tool = {"id": block.get("id") or "", "name": block.get("name") or "", "arguments": ""}


def _anthropic_tool(tool) -> dict:
    return {"name": tool.name, "description": tool.description, "input_schema": tool.parameters}


def _tool_use_block(call: LlmToolCall) -> dict:
    return {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}


def _tool_result_block(result: dict) -> dict:
    call_id = str(result.get("id") or "")
    if not call_id:
        raise ValueError("tool result is missing tool_call_id")
    return {"type": "tool_result", "tool_use_id": call_id, "content": json.dumps(result)}


def _delta_events(delta: dict, tool: dict | None, blocks: list[dict]) -> Iterator[LlmEvent]:
    if delta.get("type") == "text_delta" and delta.get("text"):
        if blocks and blocks[-1].get("type") == "text":
            blocks[-1]["text"] = str(blocks[-1].get("text") or "") + str(delta.get("text"))
        yield LlmEvent(kind="text", text=str(delta.get("text")))
    if delta.get("type") == "thinking_delta" and blocks:
        blocks[-1]["thinking"] = str(blocks[-1].get("thinking") or "") + str(delta.get("thinking") or "")
    if delta.get("type") == "signature_delta" and blocks:
        blocks[-1]["signature"] = str(delta.get("signature") or "")
    if delta.get("type") == "input_json_delta" and tool is not None:
        tool["arguments"] += str(delta.get("partial_json") or "")


def _tool_call(tool: dict) -> LlmToolCall:
    raw = tool.get("arguments") or "{}"
    try:
        arguments = json.loads(raw)
    except json.JSONDecodeError:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}
    return LlmToolCall(id=str(tool.get("id") or ""), name=str(tool.get("name") or ""), arguments=arguments)


class _HttpxStream:
    def __init__(self, api_key: str, payload: dict, timeout: float) -> None:
        import httpx

        self._response = httpx.stream(
            "POST",
            API_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": API_VERSION,
                "content-type": "application/json",
            },
            json=payload,
            timeout=timeout,
        )
        self._opened = self._response.__enter__()
        if self._opened.status_code in {401, 403}:
            self.close()
            raise AnthropicAuthError("ANTHROPIC_API_KEY was rejected")
        self._opened.raise_for_status()

    def __iter__(self):
        event_name = ""
        data_lines: list[str] = []
        for line in self._opened.iter_lines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
                continue
            if line.startswith("data:"):
                data_lines.append(line[5:].strip())
                continue
            if line == "" and data_lines:
                payload = json.loads("\n".join(data_lines))
                data_lines = []
                if event_name == "error" or payload.get("type") == "error":
                    raise RuntimeError(str((payload.get("error") or {}).get("message") or "Anthropic stream failed"))
                yield payload
                event_name = ""

    def close(self) -> None:
        self._response.__exit__(None, None, None)
