"""F10. Credit the deposit and apply the tenant tax rate. No model total."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class InvoiceModule(ChainModule):
    key = "F10"
    name = "Job completion and invoice"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a6", "Build the invoice"), _invoice),)


def _invoice(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("change_order") and state.get("customer_accepted") is not True:
        return {"status": "waiting_customer", "sent": False, "stop": True}
    subtotal = int(state.get("subtotal_cents") or 0)
    deposit = int(state.get("deposit_cents") or 0)
    net = max(subtotal - deposit, 0)
    tax = net * int(state.get("tax_bps") or 0) // 10_000
    balance = net + tax
    target = "F11" if balance > 0 else "F12"
    return {"balance_cents": balance, "tax_cents": tax, "handoff": target, "sent": False}
