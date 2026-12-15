"""F14. A code and a credit only after the referred job is paid."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry


class ReferralModule(ChainModule):
    key = "F14"
    name = "Referral loop"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a3", "Open the referred lead"), _refer),)


def _refer(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("program_on") is not True:
        return {"status": "off", "sent": False, "stop": True}
    referrer = str(state.get("referrer_id") or "")
    referred = str(state.get("referred_id") or "")
    if not referrer or referrer == referred:
        return {"status": "ineligible", "credit": False, "sent": False, "stop": True}
    if state.get("job_paid") is not True:
        return {"status": "lead_opened", "handoff": "F1", "credit": False, "sent": False}
    return {"status": "credited", "credit": True, "sent": False}
