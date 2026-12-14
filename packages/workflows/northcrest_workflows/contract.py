"""The node contract every F-workflow implements."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field


class FailurePolicy(BaseModel):
    """What the executor does when a node raises. Exhaustion hands the run to F23."""

    max_retries: int = Field(default=3, ge=0, le=5)
    backoff_seconds: float = Field(default=0.2, ge=0, le=8)
    backoff_multiplier: float = Field(default=2.0, ge=1, le=4)
    max_backoff_seconds: float = Field(default=8.0, ge=0, le=30)
    timeout_seconds: float = Field(default=30.0, ge=0, le=120)
    dead_letter: bool = True
    on_exhausted: str = "F23"


class Handoff(BaseModel):
    """A typed jump to another F-node. The canvas edge is this handoff made real."""

    target: str
    reason: str
    source_node: str = ""
    channel: str = ""


@dataclass(frozen=True)
class WorkflowNode:
    """One F-node. `build_graph` returns a compiled LangGraph. Stubs raise instead of running."""

    id: str
    name: str
    version: str
    department: str
    summary: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    config_model: type[BaseModel]
    build_graph: Callable[..., Any]
    read_output: Callable[[dict], BaseModel]
    ports: tuple[str, ...] = ()
    handoffs: tuple[str, ...] = ()
    runnable: bool = False
    failure: FailurePolicy = field(default_factory=FailurePolicy)

    def published_schemas(self) -> dict[str, dict]:
        return {
            "input": self.input_model.model_json_schema(),
            "output": self.output_model.model_json_schema(),
            "config": self.config_model.model_json_schema(),
        }
