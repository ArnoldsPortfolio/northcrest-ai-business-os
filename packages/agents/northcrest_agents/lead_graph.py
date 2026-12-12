"""F1 lead capture as a LangGraph. Tenant is already bound by the caller."""

from langgraph.graph import END, START, StateGraph
from northcrest_contracts.commands import ScoreLead
from northcrest_contracts.state import GraphState
from northcrest_core.scoring import LeadScorer


def _capture(state: GraphState) -> dict:
    return {"trace": ["normalize_payload_tag_source_campaign"], "source": state.get("source") or "web"}


def _route_ready(state: GraphState) -> str:
    if not state.get("name") or not state.get("phone"):
        return "missing"
    return "ready"


def build_lead_graph():
    graph = StateGraph(GraphState)
    graph.add_node("normalize_payload_tag_source_campaign", _capture)
    graph.add_edge(START, "normalize_payload_tag_source_campaign")
    graph.add_conditional_edges(
        "normalize_payload_tag_source_campaign",
        _route_ready,
        {"ready": END, "missing": END},
    )
    return graph.compile()


def score_lead(state: GraphState) -> dict:
    scored = LeadScorer().score(
        ScoreLead(
            timeline=str(state.get("timeline") or "this_week"),
            budget_cents=int(state.get("budget_cents") or 0),
            decision_maker=bool(state.get("decision_maker", True)),
            has_phone=bool(state.get("phone")),
            has_name=bool(state.get("name")),
            referral=bool(state.get("referral")),
            urgency=str(state.get("urgency") or "standard"),
            tier_a_min=int(state.get("tier_a_min") or 70),
            tier_b_min=int(state.get("tier_b_min") or 40),
        )
    )
    return {"lead_score": scored.score, "tier": scored.tier, "score_reasons": list(scored.reasons)}
