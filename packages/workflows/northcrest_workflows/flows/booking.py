"""F5. Hold a slot the calendar actually offered. No model."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import calendar


class BookingModule(ChainModule):
    key = "F5"
    name = "Booking and scheduling"

    def ports(self) -> tuple[str, ...]:
        return ("CalendarPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a3", "Hold the chosen slot", port="CalendarPort"), _hold),)


def _hold(state: dict, tools: ToolRegistry) -> dict:
    book = calendar(tools.require("CalendarPort"))
    offered = book.offer(3)
    chosen = str(state.get("slot_id") or "")
    ids = {str(slot.get("id")) for slot in offered}
    if chosen not in ids:
        return {"held": False, "stop": True, "sent": False, "reason": "slot was not offered"}
    result = book.hold({"id": chosen})
    if not result.get("ok"):
        return {"held": False, "conflict": True, "stop": True, "sent": False}
    return {"held": True, "appointment_id": result.get("appointment_id"), "handoff": "F6", "sent": False}
