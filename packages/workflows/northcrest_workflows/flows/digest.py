"""F21. Ten lines filled from the counts. The prose cannot add a figure."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import notify


class DigestModule(ChainModule):
    key = "F21"
    name = "Owner digest"

    def ports(self) -> tuple[str, ...]:
        return ("NotifyPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a4", "Write the digest", port="NotifyPort"), _digest),)


def _digest(state: dict, tools: ToolRegistry) -> dict:
    counts = {
        "leads": int(state.get("leads") or 0),
        "bookings": int(state.get("bookings") or 0),
        "open_invoices": int(state.get("open_invoices") or 0),
    }
    lines = [f"{name}: {value}" for name, value in counts.items()]
    urgent = int(state.get("unacked_escalations") or 0) > 0
    if urgent:
        desk = notify(tools.require("NotifyPort"))
        task_id = desk.task({"reason": "digest_urgent"})
        return {"lines": lines, "urgent": True, "task_id": task_id, "handoff": "F22", "sent": False}
    return {"lines": lines, "urgent": False, "sent": False}
