"""F4. Score in domain code. A model does not pick the tier."""

from northcrest_contracts.commands import ScoreLead
from northcrest_core.scoring import LeadScorer
from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

_SCORER = LeadScorer()


class QualificationModule(ChainModule):
    key = "F4"
    name = "Qualification and scoring"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("a3", "Score the lead"), _score),)


def _score(state: dict, _tools: ToolRegistry) -> dict:
    areas = state.get("service_areas") or ["89101"]
    if str(state.get("postal_code") or "") not in set(areas):
        return {"tier": "out", "handoff": "", "stop": True, "sent": False}
    scored = _SCORER.score(
        ScoreLead(
            timeline=str(state.get("timeline") or ""),
            budget_cents=int(state.get("budget_cents") or 0),
            decision_maker=bool(state.get("decision_maker")),
            has_phone=bool(state.get("phone")),
            has_name=bool(state.get("name")),
            referral=bool(state.get("referral")),
            urgency=str(state.get("urgency") or "standard"),
            tier_a_min=int(state.get("tier_a_min") or 70),
            tier_b_min=int(state.get("tier_b_min") or 40),
        )
    )
    target = "F5" if scored.tier in {"A", "B"} else "F13"
    return {"score": scored.score, "tier": scored.tier, "reasons": list(scored.reasons), "handoff": target, "sent": False}
