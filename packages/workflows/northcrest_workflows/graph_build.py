"""Compile a diagram spec into a LangGraph. F2–F23 reuse this without a new executor."""

import operator
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph


class FlowState(TypedDict, total=False):
    data: dict[str, Any]
    trace: Annotated[list[str], operator.add]


@dataclass(frozen=True)
class Step:
    id: str
    kind: str
    title: str
    owner: str = ""
    port: str = ""
    next_id: str = ""
    branches: tuple[tuple[str, str], ...] = ()
    handoff_target: str = ""
    handoff_reason: str = ""
    channel: str = ""
    terminal_status: str = ""


def compile_flow(
    steps: tuple[Step, ...],
    actions: dict[str, Callable[[dict], dict]],
    routes: dict[str, Callable[[FlowState], str]],
):
    graph = StateGraph(FlowState)
    entry = _entry(steps)
    for step in steps:
        graph.add_node(step.id, _runner(step, actions.get(step.id)))
    graph.add_edge(START, entry)
    for step in steps:
        _wire(graph, step, routes)
    return graph.compile()


def flag_route(flag: str) -> Callable[[FlowState], str]:
    """Decision functions only read a flag. The node before them records the answer."""

    def route(state: FlowState) -> str:
        data = state.get("data") or {}
        if data.get(flag):
            return "Yes"
        return "No"

    return route


def _entry(steps: tuple[Step, ...]) -> str:
    for step in steps:
        if step.kind == "start":
            return step.id
    raise ValueError("A flow needs a start step")


def _wire(graph, step: Step, routes: dict[str, Callable[[FlowState], str]]) -> None:
    if step.kind == "decision":
        graph.add_conditional_edges(step.id, routes[step.id], dict(step.branches))
        return
    if step.kind in {"handoff", "end"}:
        graph.add_edge(step.id, END)
        return
    if step.next_id:
        graph.add_edge(step.id, step.next_id)


def _runner(step: Step, action: Callable[[dict], dict] | None):
    def run(state: FlowState) -> dict:
        data = dict(state.get("data") or {})
        extra = _effect(step, action, data)
        if extra:
            data.update(extra)
        return {"data": data, "trace": [step.id]}

    return run


def _effect(step: Step, action: Callable[[dict], dict] | None, data: dict) -> dict:
    if step.kind == "handoff":
        return _handoff(step)
    if step.kind == "end":
        return {"terminal_status": step.terminal_status}
    if action is None:
        return {}
    return action(data) or {}


def _handoff(step: Step) -> dict:
    return {
        "handoff_target": step.handoff_target,
        "handoff_reason": step.handoff_reason,
        "routing_channel": step.channel,
        "terminal_status": "routed",
    }
