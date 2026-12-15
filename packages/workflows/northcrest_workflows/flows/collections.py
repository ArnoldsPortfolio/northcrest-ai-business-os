"""F11. A date ladder. The owner writes off. The agent does not."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy, VerifierGate
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.session import StaffSession


class CollectionsModule(ChainModule):
    key = "F11"
    name = "Payment and collections"

    def steps(self) -> tuple[ChainStep, ...]:
        return (
            ChainStep(StepPolicy("d1", "Payment state"), _state),
            ChainStep(StepPolicy("a6", "Write off"), _write_off),
        )


def _state(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("paid") is True:
        return {"handoff": "F12", "sent": False}
    if state.get("dispute") is True:
        return {"handoff": "F22", "sent": False}
    day = int(state.get("day") or 0)
    if day >= 14:
        return {"next": "final_notice", "sent": False}
    if day >= 7:
        return {"next": "day_7", "sent": False}
    if day >= 3:
        return {"next": "day_3", "sent": False}
    return {"next": "retry_card", "sent": False}


def _write_off(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("handoff") or state.get("write_off") is not True:
        return {}
    session = StaffSession(str(state.get("tenant_id") or ""), str(state.get("role") or "owner"))
    refusal = VerifierGate().refusal(session, StepPolicy("a6", "Write off", action_kind="write_off"), state, {})
    if refusal:
        return {"status": "needs_owner", "error": refusal, "sent": False, "stop": True}
    return {"status": "written_off", "sent": False}
