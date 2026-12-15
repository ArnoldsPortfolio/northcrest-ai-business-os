"""F13. Clocks and price stay a script. An open reply is the sales follow-up agent."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.events import RunResult
from northcrest_harness.gates import StepPolicy
from northcrest_harness.loop import AgentLoop, AgentModel
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.session import StaffSession

_CLOSED = frozenset({"yes", "no", "stop", "confirm", "cancel"})


class FollowUpModule(ChainModule):
    """The scripted half: eligibility and the catalog price. No model."""

    key = "F13"
    name = "Sales follow-up"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d1", "Plan eligibility"), _plan),)


def _plan(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("plan_eligible") is not True:
        return {"status": "ineligible", "price_cents": 0, "sent": False, "stop": True}
    price = int(state.get("catalog_price_cents") or 0)
    reply = str(state.get("reply") or "").strip().lower()
    if reply in _CLOSED or not reply:
        return {"status": "script", "price_cents": price, "open_reply": False, "sent": False}
    return {"status": "open", "price_cents": price, "open_reply": True, "sent": False}


def run_follow_up(payload: dict, session: StaffSession, model: AgentModel, tools: dict[str, object]) -> RunResult:
    """Run the script, then the agent only when the reply is not a closed label."""
    from northcrest_harness.chain import ChainHarness

    scripted = ChainHarness().run(FollowUpModule(), payload, session, tools)
    if scripted.output.get("open_reply") is not True:
        return scripted
    turn = AgentLoop().turn(
        "sales_follow_up",
        payload,
        session,
        model,
        ("snapshot",),
        tools,
    )
    output = {**scripted.output, **turn.output, "price_cents": scripted.output.get("price_cents")}
    return RunResult("F13", turn.status, output, scripted.events + turn.events)
