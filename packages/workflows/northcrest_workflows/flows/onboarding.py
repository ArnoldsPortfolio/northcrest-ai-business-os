"""F18. Go-live stays off until the isolation test passes."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class OnboardingModule(ChainModule):
    key = "F18"
    name = "Tenant onboarding"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d1", "Isolation gate"), _gate),)


def _gate(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("isolation_passed") is not True:
        return {"go_live": False, "status": "blocked", "sent": False, "stop": True}
    if state.get("test_call_passed") is not True:
        return {"go_live": False, "status": "needs_test_call", "sent": False, "stop": True}
    return {"go_live": True, "status": "live", "sent": False}
