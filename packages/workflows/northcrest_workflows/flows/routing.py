"""F1. One lead, then a handoff. No model."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import crm


class RoutingModule(ChainModule):
    key = "F1"
    name = "Lead capture and routing"

    def ports(self) -> tuple[str, ...]:
        return ("CrmPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("n1", "Create or merge the lead", port="CrmPort"), _capture),)


def _capture(state: dict, tools: ToolRegistry) -> dict:
    if not state.get("source"):
        return {"status": "rejected", "stop": True, "sent": False}
    book = crm(tools.require("CrmPort"))
    external = str(state.get("external_id") or "")
    found = book.find(external)
    if found is not None:
        return {"duplicate": True, "lead_id": found, "handoff": "F4", "sent": False}
    lead_id = book.create(external, str(state.get("name") or ""))
    if state.get("live_call") is True:
        return {"lead_id": lead_id, "handoff": "F3", "sent": False}
    channel = _channel(state)
    return {"lead_id": lead_id, "handoff": "F2", "channel": channel, "sent": False}


def _channel(state: dict) -> str:
    if state.get("sms_consent") is True:
        return "sms"
    if state.get("email_consent") is True:
        return "email"
    return "none"
