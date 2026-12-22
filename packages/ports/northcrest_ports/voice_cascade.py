"""Streaming cascade ports for the phone receptionist.

STT, the text model, TTS, and call control each sit behind a protocol so a later
adapter can replace one stage. These types carry no vendor SDK and no tenant id:
the company comes from the verified call, never from a model or a request body.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class SttEvent:
    """One speech event. kind is partial, final, or end_of_turn."""

    kind: str
    text: str


@dataclass(frozen=True)
class LlmTool:
    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class LlmMessage:
    role: str
    content: str


@dataclass(frozen=True)
class LlmToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class LlmTurnRequest:
    """One model turn. instructions and tools are only the current call state."""

    instructions: str
    messages: tuple[LlmMessage, ...]
    tools: tuple[LlmTool, ...]
    tool_results: tuple[dict, ...] = ()
    tool_calls: tuple[LlmToolCall, ...] = ()


@dataclass(frozen=True)
class LlmEvent:
    """kind is text, tool_calls, usage, or done."""

    kind: str
    text: str = ""
    tool_calls: tuple[LlmToolCall, ...] = field(default_factory=tuple)
    input_tokens: int = 0
    output_tokens: int = 0


class SttPort(Protocol):
    def start(self) -> None: ...

    def feed(self, audio: bytes) -> None: ...

    def events(self) -> Iterator[SttEvent]: ...

    def close(self) -> None: ...


class LlmPort(Protocol):
    def stream_turn(self, request: LlmTurnRequest) -> Iterator[LlmEvent]: ...


class TtsPort(Protocol):
    def stream(self, text: str) -> Iterator[bytes]: ...

    def cancel(self) -> None: ...


class CallControlPort(Protocol):
    def transfer(self, call_sid: str, number: str) -> None: ...

    def hangup(self, call_sid: str) -> None: ...

    def failover(self, call_sid: str) -> None: ...
