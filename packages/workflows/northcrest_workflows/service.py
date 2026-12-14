"""Use cases the HTTP layer calls. Authz is checked before any write."""

from northcrest_workflows.access import manage_refusal, read_refusal
from northcrest_workflows.dag import validate_graph
from northcrest_workflows.entitlements import list_entitlements, require_enabled, set_entitlement
from northcrest_workflows.errors import WorkflowForbidden, WorkflowRejected
from northcrest_workflows.executor import execute
from northcrest_workflows.registry import NodeRegistry, production_registry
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


def create_workflow(conn, name: str, nodes: list[dict], edges: list[dict], actor: str) -> dict:
    prepared = _prepared(nodes, edges)
    validate_graph(prepared[0], prepared[1], _REGISTRY, activating=False)
    store = WorkflowStore(conn)
    store.sync(_REGISTRY)
    return store.insert_workflow(name, prepared[0], prepared[1], actor)


def update_workflow(conn, workflow_id: str, name: str, nodes: list[dict], edges: list[dict]) -> dict:
    prepared = _prepared(nodes, edges)
    validate_graph(prepared[0], prepared[1], _REGISTRY, activating=False)
    return WorkflowStore(conn).update_workflow(workflow_id, name, prepared[0], prepared[1])


def read_workflow(conn, workflow_id: str) -> dict:
    return WorkflowStore(conn).get_workflow(workflow_id)


def activate(conn, workflow_id: str) -> dict:
    store = WorkflowStore(conn)
    graph = store.get_workflow(workflow_id)
    validate_graph(graph["nodes"], graph["edges"], _REGISTRY, activating=True)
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
