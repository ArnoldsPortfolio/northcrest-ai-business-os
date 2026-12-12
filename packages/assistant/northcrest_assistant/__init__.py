"""Personal Assistant Agent. The API wires adapters; this package only exports the service."""

from northcrest_assistant.service import AssistantService

__all__ = ["AssistantService"]
