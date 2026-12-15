"""F16. Match the books. A person submits payroll."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy, VerifierGate
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.session import StaffSession


class FinanceModule(ChainModule):
    key = "F16"
    name = "Finance back office"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d1", "Variance and payroll"), _books),)


def _books(state: dict, _tools: ToolRegistry) -> dict:
    expected = int(state.get("expected_cents") or 0)
    actual = int(state.get("actual_cents") or 0)
    variance = abs(actual - expected)
    limit = expected * 10 // 100 if expected else 0
    if state.get("submit_payroll") is True:
        session = StaffSession(str(state.get("tenant_id") or ""), str(state.get("role") or "owner"))
        refusal = VerifierGate().refusal(session, StepPolicy("b3", "Payroll", action_kind="submit_payroll"), state, {})
        if refusal:
            return {"status": "needs_owner", "error": refusal, "sent": False, "stop": True}
        return {"status": "payroll_ready", "sent": False}
    if expected and variance > limit:
        return {"status": "owner_queue", "variance_cents": variance, "sent": False, "stop": True}
    return {"status": "reconciled", "variance_cents": variance, "sent": False}
