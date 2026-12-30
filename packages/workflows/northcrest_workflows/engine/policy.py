"""Ask the existing policy engine what an approval_gate's action may do. A gate always needs a person unless the policy denies the action outright."""

from northcrest_governance.engine import PolicyEngine
from northcrest_governance.models import CandidateAction


def policy_check(engine: PolicyEngine, tenant_id: str):
    def check(step, run: dict) -> str:
        candidate = CandidateAction(
            agent_key="workflow",
            action_kind=step.action,
            role="system",
            arguments=run["payload"],
            schema={},
            session_tenant_id=tenant_id,
            text="",
            run_id=run["id"],
        )
        return engine.decide(candidate).outcome

    return check
