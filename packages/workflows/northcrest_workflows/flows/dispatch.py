"""F9. Match skill and area with a query. A model does not pick the technician."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import field


class DispatchModule(ChainModule):
    key = "F9"
    name = "Job dispatch"

    def ports(self) -> tuple[str, ...]:
        return ("FieldPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a3", "Match a technician", port="FieldPort"), _match),)


def _match(state: dict, tools: ToolRegistry) -> dict:
    roster = field(tools.require("FieldPort"))
    found = roster.match(str(state.get("skill") or ""), str(state.get("area") or ""))
    if not found:
        return {"assigned": False, "widen": True, "sent": False, "stop": True}
    return {"assigned": True, "technician_id": found, "handoff": "F10", "sent": False}
