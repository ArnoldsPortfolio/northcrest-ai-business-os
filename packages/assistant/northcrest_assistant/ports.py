"""Ports for the Personal Assistant Agent. No method takes a tenant id."""

from datetime import datetime
from typing import Protocol

from northcrest_assistant.schemas import (
    AudioClip,
    EphemeralSession,
    GateRef,
    GateRequest,
    Memory,
    ModelReply,
    ModelRequest,
    NewMemory,
    NewMessage,
    NewSuggestion,
    NewThread,
    RealtimeSessionRequest,
    StructuredRequest,
    Suggestion,
    SuggestionDecision,
    SynthesisRequest,
    ThreadRecord,
    Transcript,
    VoiceChoice,
)


class ModelPort(Protocol):
    def respond(self, request: ModelRequest) -> ModelReply: ...

    def structured(self, request: StructuredRequest) -> dict: ...


class SpeechToTextPort(Protocol):
    def transcribe(self, clip: AudioClip) -> Transcript: ...


class TextToSpeechPort(Protocol):
    """Declared for later push-to-talk capture. Desk replies use VoiceSynthesizer."""

    def speak(self, text: str, voice: VoiceChoice) -> AudioClip: ...


class VoiceSynthesizer(Protocol):
    """Speaks one assistant reply. The voice id is already in the catalog."""

    def synthesize(self, request: SynthesisRequest) -> AudioClip: ...


class RealtimeSessionPort(Protocol):
    def mint(self, session: RealtimeSessionRequest) -> EphemeralSession: ...


class FleetReadPort(Protocol):
    def metrics(self) -> list[dict]: ...

    def activity(self, limit: int) -> list[dict]: ...

    def counts(self) -> dict[str, int]: ...

    def list_records(self, kind: str, limit: int) -> list[dict]: ...

    def find_person(self, query: str) -> list[dict]: ...

    def recent_events(self, since: datetime, limit: int) -> list[dict]: ...

    def sales_summary(self, start: datetime, end: datetime, limit: int = 5) -> dict: ...

    def upcoming(self, start: datetime, end: datetime, limit: int) -> list[dict]: ...

    def revenue_snapshot(self, start: datetime, end: datetime) -> dict: ...


class ThreadStorePort(Protocol):
    """Threads and messages. The spec's store has no separate port; the service must not import adapters."""

    def list_threads(self, owner_user_id: str, limit: int, agent_key: str | None = None) -> list[ThreadRecord]: ...

    def recent_for_agent(self, owner_user_id: str, agent_key: str, limit: int) -> list[dict]: ...

    def create_thread(self, draft: NewThread) -> ThreadRecord: ...

    def get_thread(self, thread_id: str, owner_user_id: str) -> ThreadRecord | None: ...

    def set_title_if_blank(self, thread_id: str, title: str) -> None: ...

    def rename_thread(self, thread_id: str, owner_user_id: str, title: str) -> ThreadRecord | None: ...

    def delete_thread(self, thread_id: str, owner_user_id: str) -> bool: ...

    def list_messages(self, thread_id: str, limit: int) -> list[dict]: ...

    def append_message(self, message: NewMessage) -> dict: ...

    def truncate_from(self, thread_id: str, message_id: str) -> int: ...


class MemoryStorePort(Protocol):
    def active_for_owner(self, owner_user_id: str, limit: int) -> list[Memory]: ...

    def insert(self, memory: NewMemory) -> Memory: ...

    def supersede(self, memory_id: str, replacement: NewMemory) -> Memory: ...

    def soft_delete(self, memory_id: str) -> None: ...


class SuggestionStorePort(Protocol):
    def open_suggestions(self, limit: int) -> list[Suggestion]: ...

    def insert_if_new(self, suggestion: NewSuggestion) -> Suggestion | None: ...

    def find_proposed(self, dedupe_key: str) -> Suggestion | None: ...

    def decide(self, decision: SuggestionDecision) -> Suggestion: ...


class HumanGatePort(Protocol):
    def open_gate(self, request: GateRequest) -> GateRef: ...

    def gate_status(self, ref: GateRef) -> str: ...


class ClockPort(Protocol):
    def now(self) -> datetime: ...
