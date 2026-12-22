"""Provider port for one live call. SignalWire and the CRM never import a vendor SDK."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class StreamConfig:
    instructions: str


@dataclass(frozen=True)
class VoiceEvent:
    kind: str
    audio: str = ""
    name: str = ""
    arguments: dict = field(default_factory=dict)
    call_id: str = ""

    @staticmethod
    def audio_out(payload: str) -> VoiceEvent:
        return VoiceEvent("audio", audio=payload)

    @staticmethod
    def speech_started() -> VoiceEvent:
        return VoiceEvent("speech_started")

    @staticmethod
    def tool(name: str, arguments: dict, call_id: str) -> VoiceEvent:
        return VoiceEvent("tool", name=name, arguments=dict(arguments), call_id=call_id)


class VoiceStreamProvider(Protocol):
    async def connect(self, config: StreamConfig) -> None: ...

    async def send_audio(self, payload_b64: str) -> None: ...

    async def cancel_response(self) -> None: ...

    async def submit_tool_result(self, call_id: str, output: str) -> None: ...

    def events(self) -> AsyncIterator[VoiceEvent]: ...

    async def close(self) -> None: ...
