"""Shapes shared by the Personal Assistant Agent. Money stays decimal until the HTTP edge."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal, TypedDict


class TurnState(TypedDict, total=False):
    thread_id: str
    owner_user_id: str
    user_text: str
    modality: str
    history: list
    fleet: dict
    instructions: str
    pending: list
    tool_results: list
    reply_text: str
    model: str
    input_tokens: int
    output_tokens: int
    tool_call_count: int
    suggestions: list
    stop_reason: str
    saved_reply: dict
    role: str
    session_tenant_id: str
    agent_key: str
    tool_names: list
    model_text: str
    policy_version: int
    governance_run_id: str
    verifier_trace: list
    verifier_attempts: int
    verifier_blocked: bool
    cost_amount: Decimal


@dataclass(frozen=True)
class ModelMessage:
    role: str
    content: str


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict
    call_id: str


@dataclass(frozen=True)
class ModelRequest:
    instructions: str
    messages: tuple[ModelMessage, ...]
    tools: tuple[ToolSpec, ...]
    fleet: dict
    tool_results: tuple[dict, ...] = ()
    reasoning_effort: str = "low"


@dataclass(frozen=True)
class ModelReply:
    text: str
    tool_calls: tuple[ToolCall, ...]
    model: str
    input_tokens: int
    output_tokens: int
    failed: bool = False


@dataclass(frozen=True)
class StructuredRequest:
    instructions: str
    payload: dict
    schema_name: str


@dataclass(frozen=True)
class NewThread:
    owner_user_id: str
    channel: str
    agent_key: str = "personal-assistant"


@dataclass(frozen=True)
class ThreadRecord:
    id: str
    owner_user_id: str
    title: str
    channel: str
    updated_at: datetime | None
    agent_key: str = "personal-assistant"


@dataclass(frozen=True)
class NewMessage:
    thread_id: str
    role: Literal["owner", "assistant", "tool"]
    modality: Literal["text", "voice"]
    body: str
    tool_name: str | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_amount: Decimal = Decimal("0")


@dataclass(frozen=True)
class NewSuggestion:
    trigger_kind: str
    thread_id: str | None
    rule_key: str
    title: str
    reason: str
    action_kind: str
    action_ref: dict
    gate_kind: str
    required_role: str
    priority: int
    money_impact_amount: Decimal | None
    score: Decimal
    dedupe_key: str


@dataclass(frozen=True)
class Suggestion:
    id: str
    thread_id: str | None
    rule_key: str
    title: str
    reason: str
    action_kind: str
    gate_kind: str
    required_role: str
    priority: int
    money_impact_amount: Decimal | None
    score: Decimal
    status: str
    dedupe_key: str


@dataclass(frozen=True)
class SuggestionDecision:
    suggestion_id: str
    status: str
    decided_by_user_id: str
    reject_reason: str = ""


@dataclass(frozen=True)
class Memory:
    id: str
    kind: str
    subject: str
    content: str
    source: str
    status: str


@dataclass(frozen=True)
class NewMemory:
    owner_user_id: str | None
    kind: str
    subject: str
    content: str
    source: str
    status: str


@dataclass(frozen=True)
class AudioClip:
    media_type: str
    content: bytes = field(repr=False)


@dataclass(frozen=True)
class SynthesisRequest:
    text: str
    voice_id: str


@dataclass(frozen=True)
class Transcript:
    text: str


@dataclass(frozen=True)
class VoiceChoice:
    name: str


@dataclass(frozen=True)
class RealtimeSessionRequest:
    voice: str


@dataclass(frozen=True)
class EphemeralSession:
    client_secret: str = field(repr=False)
    expires_at: datetime


@dataclass(frozen=True)
class GateRequest:
    action_kind: str
    action_ref: dict
    summary: str


@dataclass(frozen=True)
class GateRef:
    ref: str
