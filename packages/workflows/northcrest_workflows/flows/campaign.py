"""F15. The owner supplies the offer. Launch waits for the verifier."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy, VerifierGate
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.session import StaffSession


class CampaignModule(ChainModule):
    key = "F15"
    name = "Marketing campaign loop"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a4", "Launch or pause"), _launch),)


def _launch(state: dict, _tools: ToolRegistry) -> dict:
    spend = int(state.get("spend_cents") or 0)
    cap = int(state.get("cap_cents") or 0)
    if cap and spend >= cap:
        return {"status": "paused", "sent": False, "stop": True}
    if state.get("launch") is not True:
        return {"status": "draft_held", "sent": False, "stop": True}
    session = StaffSession(str(state.get("tenant_id") or ""), str(state.get("role") or "owner"))
    refusal = VerifierGate().refusal(session, StepPolicy("a4", "Launch", action_kind="launch_ad"), state, {})
    if refusal:
        return {"status": "needs_owner", "error": refusal, "sent": False, "stop": True}
    return {"status": "launched", "mocked": True, "sent": False}
