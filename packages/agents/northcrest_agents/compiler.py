"""Compile one flow spec into a LangGraph subgraph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from langgraph.graph import END, START, StateGraph
from northcrest_contracts.state import GraphState
from northcrest_governance.fleet import action_kind_for
from northcrest_governance.service import GovernanceService


@dataclass
class FlowSpec:
    name: str
    agent: str
    sector: str
    start: str
    nodes: dict[str, str]
    edges: list[tuple[str, str]] = field(default_factory=list)
    decisions: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)
    handoffs: dict[str, str] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    terminals: dict[str, str] = field(default_factory=dict)


def compile_flow(
    spec: FlowSpec,
    routes: dict[str, Callable],
    handlers: dict[str, Callable],
    gate: GovernanceService | None = None,
) -> object:
    chosen = gate or default_gate()
    graph = StateGraph(GraphState)
    for node_id, kind in spec.nodes.items():
        graph.add_node(node_id, _node(node_id, kind, spec, handlers, chosen))
    graph.add_edge(START, spec.start)
    decided = {item[0] for item in spec.decisions}
    for src, dst in spec.edges:
        if src not in decided:
            graph.add_edge(src, dst)
    for node_id, route_name, labels in spec.decisions:
        graph.add_conditional_edges(node_id, routes[route_name], labels)
    for node_id, kind in spec.nodes.items():
        if kind in {"handoff", "terminal"}:
            graph.add_edge(node_id, END)
    return graph.compile()


def default_gate() -> GovernanceService:
    global _DEFAULT_GATE
    if _DEFAULT_GATE is None:
        _DEFAULT_GATE = GovernanceService.builtin()
    return _DEFAULT_GATE


_DEFAULT_GATE: GovernanceService | None = None


def _node(node_id: str, kind: str, spec: FlowSpec, handlers: dict[str, Callable], gate: GovernanceService) -> Callable:
    def run(state: GraphState) -> dict:
        update = _effect(node_id, kind, spec, handlers, state, gate)
        update["trace"] = [node_id]
        return update

    return run


def _effect(
    node_id: str,
    kind: str,
    spec: FlowSpec,
    handlers: dict[str, Callable],
    state: GraphState,
    gate: GovernanceService,
) -> dict:
    if state.get("policy_blocked") and kind == "handoff":
        return {"handoff_flow": None}
    if state.get("policy_blocked") and kind == "action":
        return {}
    if kind == "handoff":
        return {
            "handoff_flow": spec.handoffs[node_id],
            "handoff_reason": spec.reasons.get(node_id, node_id),
            "active_agent": spec.handoffs[node_id],
            "workflow_status": "handed_off",
        }
    if kind == "terminal":
        return _terminal(node_id, spec, state)
    if kind == "action":
        return _action(node_id, spec, handlers, state, gate)
    if node_id in handlers:
        return handlers[node_id](state) or {}
    return {}


def _terminal(node_id: str, spec: FlowSpec, state: GraphState) -> dict:
    if state.get("policy_blocked"):
        return {"handoff_flow": None, "workflow_status": state.get("workflow_status") or "awaiting_approval"}
    return {"handoff_flow": None, "workflow_status": spec.terminals[node_id]}


def _action(node_id: str, spec: FlowSpec, handlers: dict[str, Callable], state: GraphState, gate: GovernanceService) -> dict:
    verdict = gate.review_action(node_id, spec.agent, state)
    traced = {
        "verifier_trace": [verdict.trace_line(action_kind_for(node_id))],
        "policy_trace": [f"{verdict.policy_outcome}: {verdict.citation}"],
    }
    if verdict.verdict != "pass":
        status = "awaiting_approval" if verdict.policy_outcome == "require_approval" else "policy_denied"
        return {**traced, "policy_blocked": True, "workflow_status": status}
    update = handlers[node_id](state) if node_id in handlers else {}
    return {**(update or {}), **traced}
