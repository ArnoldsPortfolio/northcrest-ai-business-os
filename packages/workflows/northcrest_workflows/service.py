"""Use cases the HTTP layer calls. Authz is checked before any write."""

from uuid import uuid4

from northcrest_workflows.access import manage_refusal, read_refusal
from northcrest_workflows.dag import validate_graph
from northcrest_workflows.entitlements import list_entitlements, require_enabled, set_entitlement
from northcrest_workflows.errors import WorkflowForbidden, WorkflowRejected
from northcrest_workflows.executor import execute
from northcrest_workflows.live import activity, demo_step
from northcrest_workflows.registry import NodeRegistry, production_registry
from northcrest_workflows.spec import (
    WorkflowSpec,
    WorkflowSpecAdapter,
    diff_specs,
    guard_replacement,
    parse_spec,
    project,
    spec_from_instances,
)
from northcrest_workflows.step_settings import StepSettingBody, StepSettings
from northcrest_workflows.store import WorkflowStore

_REGISTRY = production_registry()


def registry() -> NodeRegistry:
    return _REGISTRY


def guard(role: str, *, manage: bool) -> None:
    refusal = manage_refusal(role) if manage else read_refusal(role)
    if refusal:
        raise WorkflowForbidden(refusal)


def list_node_types(conn) -> dict:
    store = WorkflowStore(conn)
    store.sync(_REGISTRY)
    items = store.list_definitions()
    items.sort(key=lambda row: int(str(row["id"])[1:]))
    return {"items": items}


def list_workflows(conn, limit: int, cursor: str | None) -> dict:
    return WorkflowStore(conn).list_workflows(_limit(limit), cursor)


def create_workflow(conn, name: str, nodes: list[dict], edges: list[dict], actor: str, spec: dict | None = None) -> dict:
    document = _document(name, nodes, edges, spec)
    projected = project(document)
    validate_graph(projected[0], projected[1], _REGISTRY, activating=False)
    store = WorkflowStore(conn)
    store.sync(_REGISTRY)
    created = store.insert_workflow(document.name, projected[0], projected[1], actor)
    store.write_next_spec(created["id"], document, 0, actor)
    return store.get_workflow(created["id"])


def update_workflow(conn, workflow_id: str, name: str, nodes: list[dict], edges: list[dict], actor: str, spec: dict | None, base_version: int | None) -> dict:
    store = WorkflowStore(conn)
    current = store.get_workflow(workflow_id)
    if current["status"] == "active":
        raise WorkflowRejected("Deactivate the workflow before editing it")
    if spec is not None and base_version is None:
        raise WorkflowRejected("Save the version you started from")
    document = _document(name, nodes, edges, spec)
    guard_replacement(WorkflowSpec.model_validate(current["spec"]), document)
    projected = project(document)
    validate_graph(projected[0], projected[1], _REGISTRY, activating=False)
    store.write_next_spec(workflow_id, document, _base(base_version, current), actor)
    store.replace_graph(workflow_id, document.name, projected[0], projected[1])
    return store.get_workflow(workflow_id)


def read_workflow(conn, workflow_id: str) -> dict:
    return WorkflowStore(conn).get_workflow(workflow_id)


def list_versions(conn, workflow_id: str) -> dict:
    return WorkflowStore(conn).list_versions(workflow_id)


def diff_versions(conn, workflow_id: str, left: int, right: int) -> dict:
    store = WorkflowStore(conn)
    store.get_workflow(workflow_id)
    return diff_specs(store.spec_at(workflow_id, left), store.spec_at(workflow_id, right))


def rollback_workflow(conn, workflow_id: str, version: int, base_version: int, actor: str) -> dict:
    store = WorkflowStore(conn)
    current = store.get_workflow(workflow_id)
    if current["status"] == "active":
        raise WorkflowRejected("Deactivate the workflow before editing it")
    document = store.spec_at(workflow_id, version)
    projected = project(document)
    validate_graph(projected[0], projected[1], _REGISTRY, activating=False)
    store.write_next_spec(workflow_id, document, base_version, actor)
    store.replace_graph(workflow_id, document.name, projected[0], projected[1])
    return store.get_workflow(workflow_id)


def activate(conn, workflow_id: str) -> dict:
    store = WorkflowStore(conn)
    graph = store.get_workflow(workflow_id)
    _activatable(graph)
    return store.set_status(workflow_id, "active")


def deactivate(conn, workflow_id: str) -> dict:
    store = WorkflowStore(conn)
    store.get_workflow(workflow_id)
    return store.set_status(workflow_id, "inactive")


def remove_workflow(conn, workflow_id: str) -> dict:
    WorkflowStore(conn).soft_delete(workflow_id)
    return {"ok": True}


def start_run(dsn: str, tenant_id: str, workflow_id: str, idempotency_key: str, payload: dict, actor: str) -> dict:
    if len(str(payload)) > 100_000:
        raise WorkflowRejected("The test payload is too large")
    return execute(dsn, tenant_id, _REGISTRY, workflow_id, idempotency_key, payload, actor)


def list_runs(conn, workflow_id: str, limit: int, cursor: str | None) -> dict:
    store = WorkflowStore(conn)
    page = store.list_runs(workflow_id, _limit(limit), cursor)
    for item in page["items"]:
        item["steps"] = store.list_steps(str(item["id"]))
    return page


def read_run(conn, run_id: str) -> dict:
    store = WorkflowStore(conn)
    run = store.get_run(run_id)
    run["steps"] = store.list_steps(run_id)
    return run


def read_steps(conn, run_id: str) -> dict:
    return {"items": WorkflowStore(conn).list_steps(run_id)}


def read_diagram(conn, workflow_id: str, node_key: str) -> dict:
    return StepSettings(conn).read(workflow_id, node_key)


def save_step_setting(conn, workflow_id: str, node_key: str, step_id: str, body: StepSettingBody) -> dict:
    return StepSettings(conn).save(workflow_id, node_key, step_id, body)


def list_modules(conn) -> dict:
    return list_entitlements(conn)


def accept_module(conn, module_key: str) -> dict:
    return require_enabled(conn, module_key)


def grant_module(platform_dsn: str, tenant_id: str, module_key: str, enabled: bool) -> dict:
    return set_entitlement(platform_dsn, tenant_id, module_key, enabled)


def platform_admin(role: str) -> None:
    if role != "platform_admin":
        raise WorkflowForbidden("Only the platform admin can change workflow modules")


def _document(name: str, nodes: list[dict], edges: list[dict], spec: dict | None) -> WorkflowSpec:
    if spec is not None:
        document = parse_spec(spec)
        return document.model_copy(update={"name": name.strip()[:120] or document.name})
    prepared = _prepared(nodes, edges)
    return spec_from_instances(name, prepared[0], prepared[1])


def _base(base_version: int | None, current: dict) -> int:
    if base_version is None:
        return int(current["version"])
    return base_version


def read_activity(conn, workflow_id: str) -> dict:
    return activity(WorkflowStore(conn).latest_run(workflow_id))


def start_demo(conn, workflow_id: str, role: str, actor: str) -> dict:
    if role != "platform_admin":
        raise WorkflowForbidden("Only the platform admin can start a demo run")
    store = WorkflowStore(conn)
    graph = store.get_workflow(workflow_id)
    step_id = _demo_target(graph["spec"])
    payload = {"demo": True, "label": "Demo run", "current_step": step_id, "step_status": "running"}
    run, _claimed = store.claim_run(workflow_id, f"demo-{uuid4()}", payload, actor)
    loaded = store.get_run(str(run["id"]))
    loaded["steps"] = store.list_steps(str(run["id"]))
    return activity(loaded)


def _demo_target(spec: dict) -> str:
    try:
        return demo_step(list(spec.get("nodes") or []))
    except ValueError as exc:
        raise WorkflowRejected(str(exc)) from exc


def _activatable(graph: dict) -> None:
    spec = WorkflowSpec.model_validate(graph["spec"])
    projected = project(spec)
    if projected[0]:
        validate_graph(projected[0], projected[1], _REGISTRY, activating=True)
        return
    if spec.key == "f1_lead_capture":
        WorkflowSpecAdapter().load_steps(spec)
        return
    if spec.key == "f2_speed_to_lead":
        raise WorkflowRejected("Speed-to-lead can't run yet. The draft can hold its steps.")
    validate_graph(graph["nodes"], graph["edges"], _REGISTRY, activating=True)


def _prepared(nodes: list[dict], edges: list[dict]) -> tuple[list[dict], list[dict]]:
    return [_node(node) for node in nodes], list(edges)


def _node(node: dict) -> dict:
    return {
        "instance_key": node["instance_key"],
        "node_key": node["node_key"],
        "config": node.get("config") or {},
        "position_x": _finite(node.get("position_x") or 0),
        "position_y": _finite(node.get("position_y") or 0),
    }


def _finite(value: float) -> float:
    number = float(value)
    if number != number or number in {float("inf"), float("-inf")}:
        raise WorkflowRejected("Node position must be a finite number")
    return number


def _limit(limit: int) -> int:
    if limit < 1 or limit > 100:
        raise WorkflowRejected("limit must be between 1 and 100")
    return limit
