"""F19. Every outbound check is this script."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import ConsentGate, StepPolicy
from northcrest_harness.registry import ToolRegistry


class ConsentModule(ChainModule):
    key = "F19"
    name = "Consent, quiet hours, recording"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d1", "Consent and quiet hours"), _evaluate),)


def _evaluate(state: dict, _tools: ToolRegistry) -> dict:
    verdict = ConsentGate().evaluate(state)
    if verdict == "block":
        return {"consent": verdict, "sent": False}
    if verdict == "defer":
        return {"consent": verdict, "sent": False, "deferred": True}
    return {"consent": "allow"}
