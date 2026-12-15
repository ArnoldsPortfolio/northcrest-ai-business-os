"""F17. A checklist. A person hires. No draft model."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class HiringModule(ChainModule):
    key = "F17"
    name = "HR hiring and roster"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d6", "Roster update"), _roster),)


def _roster(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("hired") is not True:
        return {"status": "checklist", "roster": False, "sent": False, "stop": True}
    if state.get("review_passed") is not True:
        return {"status": "waiting_review", "roster": False, "sent": False, "stop": True}
    return {"status": "on_roster", "roster": True, "technician_id": state.get("person_id"), "sent": False}
