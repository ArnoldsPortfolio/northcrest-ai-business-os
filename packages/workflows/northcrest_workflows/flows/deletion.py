"""F20. Verify first. A chat turn cannot delete."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class DeletionModule(ChainModule):
    key = "F20"
    name = "Data deletion or export"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a5", "Delete or export"), _act),)


def _act(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("from_chat") is True:
        return {"deleted": False, "handoff": "F20", "sent": False, "stop": True}
    if state.get("verified") is not True:
        return {"deleted": False, "handoff": "F22", "sent": False}
    kind = "export" if state.get("export") is True else "delete"
    return {"deleted": kind == "delete", "kind": kind, "audit": {"action": kind}, "sent": False}
