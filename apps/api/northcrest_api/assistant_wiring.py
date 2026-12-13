"""Composition root for the Personal Assistant Agent. This is the only place that builds the model client."""

import os
from dataclasses import dataclass

from northcrest_adapters.assistant_store import AssistantSuggestionRepository, AssistantThreadStore
from northcrest_adapters.fleet_read import PostgresFleetRead
from northcrest_adapters.mock_model import MockModelAdapter
from northcrest_adapters.openai_model import OpenAIModelAdapter
from northcrest_assistant.clock import SystemClock
from northcrest_assistant.graph import AssistantGraph
from northcrest_assistant.ports import ModelPort
from northcrest_assistant.service import AssistantService
from northcrest_assistant.tools import ToolRunner
from psycopg import Connection


@dataclass(frozen=True)
class ModelBinding:
    port: ModelPort
    mode: str
    model_name: str


def build_model_binding() -> ModelBinding:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("ASSISTANT_MODEL", "gpt-6-luna").strip() or "gpt-6-luna"
    if not key:
        return ModelBinding(port=MockModelAdapter(), mode="mock", model_name=model)
    effort = os.environ.get("ASSISTANT_REASONING_EFFORT", "low").strip() or "low"
    port = OpenAIModelAdapter(model=model, api_key=key, reasoning_effort=effort)
    return ModelBinding(port=port, mode="live", model_name=model)


def build_assistant(conn: Connection, binding: ModelBinding | None = None) -> AssistantService:
    chosen = binding or build_model_binding()
    fleet = PostgresFleetRead(conn)
    threads = AssistantThreadStore(conn)
    suggestions = AssistantSuggestionRepository(conn)
    tools = ToolRunner(fleet, SystemClock())
    graph = AssistantGraph(model=chosen.port, fleet=fleet, threads=threads, suggestions=suggestions, tools=tools)
    voice_mode = os.environ.get("ASSISTANT_VOICE_MODE", "push_to_talk").strip() or "push_to_talk"
    return AssistantService(
        graph=graph,
        threads=threads,
        suggestions=suggestions,
        mode=chosen.mode,
        model_name=chosen.model_name,
        voice_mode=voice_mode,
    )
