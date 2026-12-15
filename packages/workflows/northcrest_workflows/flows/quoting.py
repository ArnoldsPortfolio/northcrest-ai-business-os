"""F7. The form supplies sku and quantity. The server prices them."""

from northcrest_contracts.commands import PriceQuote, SkuQty
from northcrest_core.quoting import CatalogItem, QuotePricer
from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

_CATALOG = {
    "AC-SVC": CatalogItem("AC-SVC", 15_000, 6_000, 1, 4),
}


class QuotingModule(ChainModule):
    key = "F7"
    name = "Quote build and approval"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a2", "Price the lines"), _price),)


def _price(state: dict, _tools: ToolRegistry) -> dict:
    raw = state.get("lines") or []
    if not raw:
        return {"status": "needs_lines", "sent": False, "stop": True}
    command = PriceQuote(
        lines=tuple(SkuQty(str(line["sku"]), int(line["qty"])) for line in raw),
        margin_floor_bps=int(state.get("margin_floor_bps") or 2000),
        approval_threshold_cents=int(state.get("approval_threshold_cents") or 50_000),
    )
    priced = QuotePricer(_CATALOG).price(command)
    if priced.unknown_sku or priced.qty_out_of_bounds:
        return {"status": "needs_owner", "sent": False, "stop": True}
    if priced.over_threshold or priced.below_floor:
        return {"status": "needs_approval", "total_cents": priced.total_cents, "sent": False, "stop": True}
    return {"status": "approved", "total_cents": priced.total_cents, "handoff": "F8", "sent": False}
