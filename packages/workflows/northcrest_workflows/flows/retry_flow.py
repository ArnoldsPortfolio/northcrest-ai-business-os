"""F23. Classify a typed failure. The budget lives on the harness."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.retry import FailureClass


class RetryModule(ChainModule):
    key = "F23"
    name = "Retry and dead-letter"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d1", "Classify the failure"), _classify),)


def _classify(state: dict, _tools: ToolRegistry) -> dict:
    kind = str(state.get("error_kind") or "other")
    classes = FailureClass()
    if classes.retries(kind):
        return {"retry": True, "error_kind": kind}
    if kind in {"unauthorized", "invalid"}:
        return {"retry": False, "error_kind": kind, "handoff": "F22" if state.get("impacts_customer") else ""}
    return {"retry": False, "error_kind": kind, "handoff": "F23"}
