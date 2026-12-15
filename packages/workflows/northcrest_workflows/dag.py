"""Acyclic tenant graphs whose edges match node schemas."""

import re

from pydantic import BaseModel, ValidationError

from northcrest_workflows.contract import WorkflowNode
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.registry import NodeRegistry

_INSTANCE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_graph(nodes: list[dict], edges: list[dict], registry: NodeRegistry, *, activating: bool) -> None:
    _nodes(nodes, registry, activating=activating)
    _edges(nodes, edges)
    if _cyclic(nodes, edges):
        raise WorkflowRejected("The workflow has a cycle")
    _schemas(nodes, edges, registry, activating=activating)
    if activating:
        _ready(nodes, edges)


def execution_order(nodes: list[dict], edges: list[dict]) -> list[dict]:
    incoming, outgoing = _links(nodes, edges)
    ready = [node["instance_key"] for node in nodes if incoming[node["instance_key"]] == 0]
    ordered: list[dict] = []
    by_id = {node["instance_key"]: node for node in nodes}
    while ready:
        key = ready.pop(0)
        ordered.append(by_id[key])
        for nxt in outgoing[key]:
            incoming[nxt] -= 1
            if incoming[nxt] == 0:
                ready.append(nxt)
    return ordered


def schemas_compatible(source: type[BaseModel], target: type[BaseModel]) -> bool:
    required = {name for name, field in target.model_fields.items() if field.is_required()}
    return required <= set(source.model_fields)


def _nodes(nodes: list[dict], registry: NodeRegistry, *, activating: bool) -> None:
    seen: set[str] = set()
    for node in nodes:
        key = str(node.get("instance_key") or "")
        if not _INSTANCE.match(key):
            raise WorkflowRejected("A node id must be 1–64 letters, numbers, _ or -")
        if key in seen:
            raise WorkflowRejected("Each node id must be unique")
        seen.add(key)
        spec = registry.get(str(node.get("node_key") or ""))
        if activating and not spec.runnable:
            raise WorkflowRejected(f"{spec.id} is coming soon")
        _config(spec, node.get("config") or {})


def _config(spec: WorkflowNode, config: dict) -> None:
    try:
        spec.config_model.model_validate(config)
    except ValidationError as exc:
        raise WorkflowRejected(f"{spec.id} config is not valid") from exc


def _edges(nodes: list[dict], edges: list[dict]) -> None:
    ids = {node["instance_key"] for node in nodes}
    seen: set[tuple[str, str]] = set()
    for edge in edges:
        source = str(edge.get("source_key") or "")
        target = str(edge.get("target_key") or "")
        if source not in ids or target not in ids:
            raise WorkflowRejected("An edge points at a missing node")
        if source == target:
            raise WorkflowRejected("A node cannot connect to itself")
        pair = (source, target)
        if pair in seen:
            raise WorkflowRejected("That connection already exists")
        seen.add(pair)


def _schemas(nodes: list[dict], edges: list[dict], registry: NodeRegistry, *, activating: bool) -> None:
    by_id = {node["instance_key"]: node for node in nodes}
    for edge in edges:
        source = registry.get(by_id[edge["source_key"]]["node_key"])
        target = registry.get(by_id[edge["target_key"]]["node_key"])
        if not activating and (not source.runnable or not target.runnable):
            continue
        if not schemas_compatible(source.output_model, target.input_model):
            raise WorkflowRejected(f"{source.id} output does not satisfy {target.id} input")


def _ready(nodes: list[dict], edges: list[dict]) -> None:
    if not nodes:
        raise WorkflowRejected("Add a node before activating")
    incoming, _outgoing = _links(nodes, edges)
    roots = [key for key, count in incoming.items() if count == 0]
    if len(roots) != 1:
        raise WorkflowRejected("A workflow needs one start node")


def _cyclic(nodes: list[dict], edges: list[dict]) -> bool:
    incoming, outgoing = _links(nodes, edges)
    ready = [key for key, count in incoming.items() if count == 0]
    seen = 0
    while ready:
        key = ready.pop()
        seen += 1
        for nxt in outgoing[key]:
            incoming[nxt] -= 1
            if incoming[nxt] == 0:
                ready.append(nxt)
    return seen != len(nodes)


def _links(nodes: list[dict], edges: list[dict]) -> tuple[dict[str, int], dict[str, list[str]]]:
    incoming = {node["instance_key"]: 0 for node in nodes}
    outgoing = {node["instance_key"]: [] for node in nodes}
    for edge in edges:
        outgoing[edge["source_key"]].append(edge["target_key"])
        incoming[edge["target_key"]] += 1
    return incoming, outgoing
