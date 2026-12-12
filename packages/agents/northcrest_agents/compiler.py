"""Compile one flow spec into a LangGraph subgraph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from langgraph.graph import END, START, StateGraph
from northcrest_contracts.state import GraphState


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
) -> object:
    graph = StateGraph(GraphState)
    for node_id, kind in spec.nodes.items():
        graph.add_node(node_id, _node(node_id, kind, spec, handlers))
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


def _node(node_id: str, kind: str, spec: FlowSpec, handlers: dict[str, Callable]) -> Callable:
    def run(state: GraphState) -> dict:
        update = _effect(node_id, kind, spec, handlers, state)
        update["trace"] = [node_id]
        return update

    return run


def _effect(node_id: str, kind: str, spec: FlowSpec, handlers: dict[str, Callable], state: GraphState) -> dict:
    if kind == "handoff":
        return {
            "handoff_flow": spec.handoffs[node_id],
            "handoff_reason": spec.reasons.get(node_id, node_id),
            "active_agent": spec.handoffs[node_id],
            "workflow_status": "handed_off",
        }
    if kind == "terminal":
        return {"handoff_flow": None, "workflow_status": spec.terminals[node_id]}
    if node_id in handlers:
        return handlers[node_id](state) or {}
    return {}
