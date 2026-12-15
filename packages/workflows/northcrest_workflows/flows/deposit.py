"""F8. Chase, accept, and a mocked payment link. The price does not move."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.tools import payments


class DepositModule(ChainModule):
    key = "F8"
    name = "Quote delivery and deposit"

    def ports(self) -> tuple[str, ...]:
        return ("PaymentsPort",)

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a5", "Deposit link", port="PaymentsPort"), _deposit),)


def _deposit(state: dict, tools: ToolRegistry) -> dict:
    if state.get("objection"):
        return {"status": "objection", "handoff": "F7", "sent": False, "price_changed": False}
    if state.get("accepted") is not True:
        return {"status": "chasing", "chase": int(state.get("chase") or 1), "sent": False, "stop": True}
    if state.get("deposit_required") is not True:
        return {"status": "job", "handoff": "F9", "sent": False}
    failures = int(state.get("payment_failures") or 0)
    if failures >= 3:
        return {"status": "failed", "handoff": "F22", "sent": False}
    port = payments(tools.require("PaymentsPort"))
    receipt = port.link({"quote_id": state.get("quote_id") or "quote"})
    if receipt.get("paid") is True:
        return {"status": "paid", "mocked": True, "handoff": "F9", "sent": False}
    return {"status": "link_sent", "mocked": True, "receipt": receipt.get("id"), "sent": False, "stop": True}
