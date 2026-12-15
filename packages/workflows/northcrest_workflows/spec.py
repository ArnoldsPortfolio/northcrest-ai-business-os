"""The one workflow document the canvas and the engine share.

Code exports a WorkflowSpec. Seed stores that document. The canvas saves the
next version of the same shape. A content hash names the bytes. The version
is the optimistic lock. Neither side keeps a second definition.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, ValidationError, model_validator

from northcrest_workflows.diagram_edges import DIAGRAM_EDGES
from northcrest_workflows.diagrams import diagram_for
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.f1.spec import F1_STEPS
from northcrest_workflows.graph_build import Step

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_FLOW = re.compile(r"^F([1-9]|1[0-9]|2[0-3])$")
_SEEDS = Path(__file__).parent / "specs"
_CODE = {
    "f1_lead_capture": "f1_lead_capture.json",
    "f2_speed_to_lead": "f2_speed_to_lead.json",
}


class NodePolicy(BaseModel):
    """How one step may act. The rule lives on the step, not on the tenant."""

    autonomy: str = "manual"
    sends: str = "none"
    after_node: str = ""
    after_result: str = ""

    @model_validator(mode="after")
    def fits(self) -> Self:
        if self.autonomy not in {"manual", "ask", "agent", "auto"}:
            raise ValueError("Autonomy must be manual, ask, agent, or auto")
        if self.sends not in {"none", "template", "model"}:
            raise ValueError("A step sends nothing, a template, or a model draft")
        if self.autonomy == "auto" and (self.sends != "template" or not self.after_node):
            raise ValueError("Auto is only for a templated send after a check.")
        if self.sends == "model" and self.autonomy != "ask":
            raise ValueError("An AI-written reply stays in Ask mode until a person approves it.")
        return self


class SpecNode(BaseModel):
    id: str
    node_key: str
    kind: str
    title: str
    config: dict = Field(default_factory=dict)
    policy: NodePolicy = Field(default_factory=NodePolicy)
    x: float = 0
    y: float = 0


class SpecEdge(BaseModel):
    source: str
    target: str
    label: str = ""


class WorkflowSpec(BaseModel):
    key: str = ""
    name: str
    nodes: list[SpecNode] = Field(default_factory=list)
    edges: list[SpecEdge] = Field(default_factory=list)


class WorkflowSpecAdapter:
    """The only translation between a code-defined flow and a WorkflowSpec."""

    def export_code(self, key: str) -> WorkflowSpec:
        if key == "f1_lead_capture":
            return _from_engine(key, "Lead capture and routing", "F1", F1_STEPS)
        if key == "f2_speed_to_lead":
            return _from_diagram(key, "Speed-to-lead", "F2", _speed_to_lead_policy())
        raise WorkflowRejected(f"Unknown code workflow {key}")

    def load_steps(self, spec: WorkflowSpec) -> tuple[Step, ...]:
        if spec.key != "f1_lead_capture":
            raise WorkflowRejected("This workflow does not compile to the lead-capture engine")
        return tuple(_as_step(node, spec.edges) for node in spec.nodes)


def code_keys() -> tuple[str, ...]:
    return tuple(_CODE)


def load_seeded_spec(key: str) -> tuple[WorkflowSpec, str]:
    raw = json.loads((_SEEDS / _CODE[key]).read_text(encoding="utf-8"))
    return WorkflowSpec.model_validate(raw["spec"]), str(raw["content_hash"])


def guard_replacement(previous: WorkflowSpec, nxt: WorkflowSpec) -> None:
    """A save may not drop a start step that is already on the workflow."""

    kept = {node.id for node in nxt.nodes}
    for node in previous.nodes:
        if node.kind == "start" and node.id not in kept:
            raise WorkflowRejected("The start step cannot be deleted.")


def parse_spec(payload: dict) -> WorkflowSpec:
    try:
        spec = WorkflowSpec.model_validate(payload)
    except ValidationError as exc:
        raise WorkflowRejected(_policy_message(exc)) from exc
    return _checked(spec)


def content_hash(spec: WorkflowSpec) -> str:
    raw = json.dumps(spec.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def spec_from_instances(name: str, nodes: list[dict], edges: list[dict]) -> WorkflowSpec:
    return _checked(
        WorkflowSpec(
            name=name,
            nodes=[_instance_node(node) for node in nodes],
            edges=[SpecEdge(source=str(edge["source_key"]), target=str(edge["target_key"]), label=str(edge.get("label") or "")) for edge in edges],
        )
    )


def project(spec: WorkflowSpec) -> tuple[list[dict], list[dict]]:
    """F-nodes the existing runner executes. Step nodes stay in the spec."""

    chosen = [node for node in spec.nodes if node.kind == "flow" and _FLOW.match(node.node_key)]
    ids = {node.id for node in chosen}
    nodes = [_projected(node) for node in chosen]
    edges = [
        {"source_key": edge.source, "target_key": edge.target}
        for edge in spec.edges
        if edge.source in ids and edge.target in ids
    ]
    return nodes, edges


def diff_specs(left: WorkflowSpec, right: WorkflowSpec) -> dict:
    left_nodes = {node.id: node for node in left.nodes}
    right_nodes = {node.id: node for node in right.nodes}
    return {
        "added_nodes": _titles(right_nodes, left_nodes),
        "removed_nodes": _titles(left_nodes, right_nodes),
        "changed_nodes": _changed(left_nodes, right_nodes),
        "added_edges": _edge_labels(right.edges, left.edges),
        "removed_edges": _edge_labels(left.edges, right.edges),
    }


def _from_engine(key: str, name: str, flow: str, steps: tuple[Step, ...]) -> WorkflowSpec:
    places = _positions(flow)
    nodes: list[SpecNode] = []
    edges: list[SpecEdge] = []
    for step in steps:
        x, y = places.get(step.id, (0.0, 0.0))
        nodes.append(_engine_node(step, x, y))
        edges.extend(_engine_edges(step))
    return WorkflowSpec(key=key, name=name, nodes=nodes, edges=edges)


def _from_diagram(key: str, name: str, flow: str, policies: dict[str, NodePolicy]) -> WorkflowSpec:
    diagram = diagram_for(flow)
    if diagram is None:
        raise WorkflowRejected(f"Missing diagram {flow}")
    nodes = [_diagram_node(step, policies.get(step.id, NodePolicy())) for step in diagram.steps]
    edges = [SpecEdge(source=source, target=target, label=label) for source, target, label in DIAGRAM_EDGES[flow]]
    return WorkflowSpec(key=key, name=name, nodes=nodes, edges=edges)


def _speed_to_lead_policy() -> dict[str, NodePolicy]:
    # a4 is the first-touch template. It sends only after d2, the emergency check, is clear.
    # a3 is the drafted reply. A model-written reply waits for a person.
    return {
        "a4": NodePolicy(autonomy="auto", sends="template", after_node="d2", after_result="clear"),
        "a3": NodePolicy(autonomy="ask", sends="model"),
    }


def _positions(flow: str) -> dict[str, tuple[float, float]]:
    diagram = diagram_for(flow)
    if diagram is None:
        return {}
    return {step.id: (round(step.x * 11, 2), round(step.y * 6, 2)) for step in diagram.steps}


def _engine_node(step: Step, x: float, y: float) -> SpecNode:
    return SpecNode(id=step.id, node_key=step.id, kind=step.kind, title=step.title, config=_engine_config(step), x=x, y=y)


def _engine_config(step: Step) -> dict[str, str]:
    pairs = {
        "owner": step.owner,
        "port": step.port,
        "handoff_target": step.handoff_target,
        "handoff_reason": step.handoff_reason,
        "channel": step.channel,
        "terminal_status": step.terminal_status,
    }
    return {key: value for key, value in pairs.items() if value}


def _engine_edges(step: Step) -> list[SpecEdge]:
    if step.branches:
        return [SpecEdge(source=step.id, target=target, label=label) for label, target in step.branches]
    if step.next_id:
        return [SpecEdge(source=step.id, target=step.next_id)]
    return []


def _diagram_node(step, policy: NodePolicy) -> SpecNode:
    return SpecNode(
        id=step.id,
        node_key=step.id,
        kind=step.kind,
        title=step.title,
        policy=policy,
        x=round(step.x * 11, 2),
        y=round(step.y * 6, 2),
    )


def _as_step(node: SpecNode, edges: list[SpecEdge]) -> Step:
    outgoing = [edge for edge in edges if edge.source == node.id]
    next_id, branches = _wiring(node.kind, outgoing)
    config = node.config
    return Step(
        node.id,
        node.kind,
        node.title,
        str(config.get("owner") or ""),
        str(config.get("port") or ""),
        next_id,
        branches,
        str(config.get("handoff_target") or ""),
        str(config.get("handoff_reason") or ""),
        str(config.get("channel") or ""),
        str(config.get("terminal_status") or ""),
    )


def _wiring(kind: str, outgoing: list[SpecEdge]) -> tuple[str, tuple[tuple[str, str], ...]]:
    if kind == "decision":
        return "", tuple((edge.label, edge.target) for edge in outgoing)
    if not outgoing:
        return "", ()
    return outgoing[0].target, ()


def _instance_node(node: dict) -> SpecNode:
    return SpecNode(
        id=str(node["instance_key"]),
        node_key=str(node["node_key"]),
        kind="flow",
        title=str(node.get("title") or node["node_key"]),
        config=dict(node.get("config") or {}),
        x=round(float(node.get("position_x") or 0), 2),
        y=round(float(node.get("position_y") or 0), 2),
    )


def _projected(node: SpecNode) -> dict:
    return {
        "instance_key": node.id,
        "node_key": node.node_key,
        "config": node.config,
        "position_x": node.x,
        "position_y": node.y,
    }


def _checked(spec: WorkflowSpec) -> WorkflowSpec:
    name = spec.name.strip()[:120] or "Workflow"
    nodes = [_round_node(node) for node in spec.nodes]
    _unique(nodes)
    _known_edges(nodes, spec.edges)
    _auto_gates(nodes)
    return spec.model_copy(update={"name": name, "nodes": nodes})


def _round_node(node: SpecNode) -> SpecNode:
    if not _ID.match(node.id):
        raise WorkflowRejected("A step id must be 1–64 letters, numbers, _ or -")
    title = node.title.strip()[:160] or node.node_key
    return node.model_copy(update={"title": title, "x": round(float(node.x), 2), "y": round(float(node.y), 2)})


def _auto_gates(nodes: list[SpecNode]) -> None:
    ids = {node.id for node in nodes}
    for node in nodes:
        if node.policy.autonomy != "auto":
            continue
        if node.policy.after_node not in ids:
            raise WorkflowRejected("An automatic send points at a check that is not on this workflow. Change it to Ask before saving.")


def _unique(nodes: list[SpecNode]) -> None:
    seen: set[str] = set()
    for node in nodes:
        if node.id in seen:
            raise WorkflowRejected("Each step id must be unique")
        seen.add(node.id)


def _known_edges(nodes: list[SpecNode], edges: list[SpecEdge]) -> None:
    ids = {node.id for node in nodes}
    seen: set[tuple[str, str, str]] = set()
    for edge in edges:
        if len(edge.label) > 40:
            raise WorkflowRejected("An edge label must be 40 characters or fewer")
        if edge.source not in ids or edge.target not in ids:
            raise WorkflowRejected("An edge points at a missing step")
        if edge.source == edge.target:
            raise WorkflowRejected("A step can't connect to itself")
        pair = (edge.source, edge.target, edge.label)
        if pair in seen:
            raise WorkflowRejected("That connection already exists")
        seen.add(pair)


def _titles(found: dict[str, SpecNode], other: dict[str, SpecNode]) -> list[str]:
    return [node.title for ident, node in found.items() if ident not in other]


def _changed(left: dict[str, SpecNode], right: dict[str, SpecNode]) -> list[str]:
    changed = []
    for ident, node in right.items():
        if ident in left and left[ident].model_dump(mode="json") != node.model_dump(mode="json"):
            changed.append(node.title)
    return changed


def _edge_labels(found: list[SpecEdge], other: list[SpecEdge]) -> list[str]:
    known = {_edge_name(edge) for edge in other}
    return [_edge_name(edge) for edge in found if _edge_name(edge) not in known]


def _edge_name(edge: SpecEdge) -> str:
    if edge.label:
        return f"{edge.source}→{edge.target} ({edge.label})"
    return f"{edge.source}→{edge.target}"


def _policy_message(exc: ValidationError) -> str:
    message = str(exc.errors()[0].get("msg") or "The workflow spec is not valid")
    prefix = "Value error, "
    if message.startswith(prefix):
        return message[len(prefix) :]
    return message
