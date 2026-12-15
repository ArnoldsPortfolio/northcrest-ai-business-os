"""The runnable F1 node."""

from contextvars import ContextVar, Token
from typing import Any

from northcrest_workflows.contract import FailurePolicy, WorkflowNode
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.f1.actions import F1Ports, bind_actions
from northcrest_workflows.f1.schemas import F1Config, F1Input, F1Output, RoutingDecision
from northcrest_workflows.f1.spec import F1_STEPS
from northcrest_workflows.graph_build import compile_flow, flag_route

_HANDOFF_NODES = frozenset({"f4a", "f3", "f2", "f2b"})
_SAVED_STEPS: ContextVar[tuple | None] = ContextVar("northcrest_f1_steps", default=None)
_ROUTES = {
    "d1": flag_route("tenant_found"),
    "d2": flag_route("duplicate_open_lead"),
    "d3": flag_route("live_call"),
    "d4": flag_route("sms_consent"),
}


def f1_node() -> WorkflowNode:
    return WorkflowNode(
        id="F1",
        name="Lead capture and routing",
        version="1",
        department="Marketing",
        summary="Every lead source ends in one tenant-scoped lead record.",
        input_model=F1Input,
        output_model=F1Output,
        config_model=F1Config,
        build_graph=build_f1_graph,
        read_output=project_f1,
        ports=("ConsentPort", "CrmPort", "LeadSourcePort", "NotifyPort", "TenancyPort"),
        handoffs=("F2", "F3", "F4"),
        runnable=True,
        failure=FailurePolicy(),
    )


def use_saved_steps(steps: tuple | None) -> Token:
    """The engine reads the stored spec for this run, then resets the token."""

    return _SAVED_STEPS.set(steps)


def reset_saved_steps(token: Token) -> None:
    _SAVED_STEPS.reset(token)


def build_f1_graph(ports: F1Ports):
    if ports is None:
        raise WorkflowRejected("F1 needs its ports")
    steps = _SAVED_STEPS.get()
    if steps is None:
        steps = F1_STEPS
    return compile_flow(steps, bind_actions(ports), _ROUTES)


def project_f1(result: dict) -> F1Output:
    data = result.get("data") or {}
    trace = [str(item) for item in result.get("trace") or []]
    return F1Output(
        lead_id=_optional(data.get("lead_id")),
        contact_id=_optional(data.get("contact_id")),
        routing_decision=_decision(data, trace),
        score=_score(data.get("score")),
        tier=str(data.get("tier") or ""),
        pipeline_stage=str(data.get("pipeline_stage") or ""),
        assigned_owner_id=_optional(data.get("assigned_owner_id")),
        terminal_status=str(data.get("terminal_status") or "routed"),
        score_basis=str(data.get("score_basis") or ""),
        trace=trace,
    )


def _decision(data: dict, trace: list[str]) -> RoutingDecision:
    return RoutingDecision(
        target=str(data.get("handoff_target") or ""),
        reason=str(data.get("handoff_reason") or ""),
        source_node=_source(trace),
        channel=str(data.get("routing_channel") or ""),
    )


def _source(trace: list[str]) -> str:
    for node_id in reversed(trace):
        if node_id in _HANDOFF_NODES:
            return node_id
    return ""


def _optional(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def _score(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
