"""F22. Stop the automated reply and leave a task. The summary is structured fields."""

from typing import Protocol, cast

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class _OpensTask(Protocol):
    def task(self, summary: dict) -> str: ...


class EscalationModule(ChainModule):
    key = "F22"
    name = "Human escalation"

    def ports(self) -> tuple[str, ...]:
        return ("NotifyPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a1", "Open the task", port="NotifyPort"), _task),)


def _task(state: dict, tools: ToolRegistry) -> dict:
    notify = cast(_OpensTask, tools.require("NotifyPort"))
    summary = {
        "contact": state.get("name") or "",
        "reason": state.get("reason") or "emergency",
        "emergency": state.get("emergency") == "hit",
    }
    task_id = notify.task(summary)
    return {"handoff_state": "human", "task_id": task_id, "summary": summary, "sent": False}
