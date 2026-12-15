"""F12. Branch on the number. A low rating never gets a public link."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import notify


class ReviewModule(ChainModule):
    key = "F12"
    name = "Review request and recovery"

    def ports(self) -> tuple[str, ...]:
        return ("NotifyPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d3", "Rating branch", port="NotifyPort"), _rate),)


def _rate(state: dict, tools: ToolRegistry) -> dict:
    if state.get("sms_consent") is False and not state.get("email"):
        return {"status": "no_channel", "sent": False, "stop": True}
    rating = state.get("rating")
    if rating is None:
        return {"status": "asked", "public": False, "sent": False, "stop": True}
    if int(rating) >= 4:
        return {"status": "public_link", "public": True, "handoff": "F14", "sent": False}
    desk = notify(tools.require("NotifyPort"))
    task_id = desk.task({"reason": "recovery", "rating": int(rating)})
    return {"status": "recovery", "public": False, "task_id": task_id, "handoff": "F22", "sent": False}
