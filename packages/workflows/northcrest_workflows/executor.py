"""Run one active workflow. Each attempt is its own transaction. Retries sleep outside the database."""

import logging
import time
from collections.abc import Callable
from uuid import UUID

from northcrest_db.session import tenant_connection
from northcrest_observability import redact_prompt
from psycopg import Connection
from pydantic import BaseModel, ValidationError

from northcrest_workflows.contract import FailurePolicy, WorkflowNode
from northcrest_workflows.dag import execution_order
from northcrest_workflows.deadline import bind_deadline, reset_deadline
from northcrest_workflows.entitlements import require_enabled
from northcrest_workflows.errors import DeadLetter, LeadInvalid, NodeFailed, NodeTimeout, WorkflowRejected
from northcrest_workflows.f1.db_ports import DbPorts
from northcrest_workflows.modules import is_module
from northcrest_workflows.registry import NodeRegistry
from northcrest_workflows.store import WorkflowStore

log = logging.getLogger("northcrest.workflows")


def execute(
    dsn: str,
    tenant_id: str,
    registry: NodeRegistry,
    workflow_id: str,
    idempotency_key: str,
    payload: dict,
    actor_id: str,
    ports_factory: Callable[[Connection], object] | None = None,
) -> dict:
    key = _key(idempotency_key)
    factory = ports_factory or DbPorts
    with tenant_connection(dsn, tenant_id) as conn:
        store = WorkflowStore(conn)
        store.sync(registry)
        graph = store.get_workflow(workflow_id)
        if graph["status"] != "active":
            raise WorkflowRejected("Activate the workflow before running it")
        _require_modules(dsn, tenant_id, graph)
        run, claimed = store.claim_run(workflow_id, key, payload, _actor(actor_id))
    if not claimed:
        return _load(dsn, tenant_id, str(run["id"]))
    token = _bind_saved_steps(graph)
    try:
        return _drive(dsn, tenant_id, registry, _driving_graph(graph), run, payload, factory)
    finally:
        if token is not None:
            from northcrest_workflows.f1.node import reset_saved_steps

            reset_saved_steps(token)


def _drive(dsn: str, tenant_id: str, registry: NodeRegistry, graph: dict, run: dict, payload: dict, factory) -> dict:
    current = payload
    try:
        ordered = execution_order(graph["nodes"], graph["edges"])
        for index, instance in enumerate(ordered):
            current = _node(dsn, tenant_id, registry, run, instance, current, index, factory)
        _finish(dsn, tenant_id, str(run["id"]), "succeeded", current, "", str(current.get("routing_decision", {}).get("target") or ""))
    except DeadLetter as exc:
        _finish(dsn, tenant_id, str(run["id"]), "dead_letter", _dead(exc), str(exc), "F23")
    except Exception as exc:
        _finish(dsn, tenant_id, str(run["id"]), "failed", {}, _safe(exc), "")
        raise
    log.info("run %s finished", run["id"])
    return _load(dsn, tenant_id, str(run["id"]))


def _node(dsn, tenant_id, registry: NodeRegistry, run: dict, instance: dict, current: dict, index: int, factory) -> dict:
    spec = registry.get(instance["node_key"])
    config = spec.config_model.model_validate(instance.get("config") or {})
    policy = _policy(spec, config)
    try:
        validated = spec.input_model.model_validate(current)
    except ValidationError as exc:
        _fail_step(dsn, tenant_id, run, instance, index, 1, current, _schema(exc))
        raise DeadLetter(_schema(exc), spec.id) from exc
    return _attempts(dsn, tenant_id, spec, config, policy, validated, run, instance, index, factory)


def _attempts(dsn, tenant_id, spec, config, policy, validated, run, instance, index, factory) -> dict:
    attempt = 0
    while True:
        attempt += 1
        try:
            return _once(dsn, tenant_id, spec, config, policy, validated, run, instance, index, attempt, factory)
        except (NodeTimeout, NodeFailed, LeadInvalid) as exc:
            _fail_step(dsn, tenant_id, run, instance, index, attempt, validated.model_dump(mode="json"), _safe(exc))
            if attempt > policy.max_retries:
                raise DeadLetter(_safe(exc), spec.id) from exc
            _pause(policy, attempt)


def _once(dsn, tenant_id, spec: WorkflowNode, config, policy, validated, run, instance, index, attempt, factory) -> dict:
    with tenant_connection(dsn, tenant_id) as conn:
        output = _invoke(spec, config, policy, validated, factory(conn))
        dumped = output.model_dump(mode="json")
        WorkflowStore(conn).add_step(
            str(run["id"]),
            index,
            instance["instance_key"],
            spec.id,
            "succeeded",
            attempt,
            validated.model_dump(mode="json"),
            dumped,
            "",
        )
        return dumped


def _invoke(spec: WorkflowNode, config: BaseModel, policy: FailurePolicy, validated: BaseModel, ports: object) -> BaseModel:
    raw = validated.model_dump(mode="json")
    raw["config"] = config.model_dump(mode="json")
    token = bind_deadline(policy.timeout_seconds)
    try:
        result = spec.build_graph(ports).invoke({"data": raw, "trace": []})
        return spec.read_output(result)
    except (NodeTimeout, LeadInvalid):
        raise
    except Exception as exc:
        raise NodeFailed(_safe(exc)) from exc
    finally:
        reset_deadline(token)


def _fail_step(dsn, tenant_id, run, instance, index, attempt, payload, error) -> None:
    status = "failed"
    with tenant_connection(dsn, tenant_id) as conn:
        WorkflowStore(conn).add_step(
            str(run["id"]),
            index,
            instance["instance_key"],
            instance["node_key"],
            status,
            attempt,
            payload,
            {},
            error,
        )


def _finish(dsn, tenant_id, run_id, status, output, error, handoff) -> None:
    with tenant_connection(dsn, tenant_id) as conn:
        WorkflowStore(conn).finish_run(run_id, status, output, error, handoff)
    log.info("run %s status %s", run_id, status)


def _load(dsn, tenant_id, run_id: str) -> dict:
    with tenant_connection(dsn, tenant_id) as conn:
        store = WorkflowStore(conn)
        run = store.get_run(run_id)
        run["steps"] = store.list_steps(run_id)
        return run


def _policy(spec: WorkflowNode, config: BaseModel) -> FailurePolicy:
    data = spec.failure.model_dump()
    for key in ("max_retries", "backoff_seconds", "timeout_seconds"):
        if hasattr(config, key):
            data[key] = getattr(config, key)
    return FailurePolicy.model_validate(data)


def _pause(policy: FailurePolicy, attempt: int) -> None:
    delay = policy.backoff_seconds * (policy.backoff_multiplier ** (attempt - 1))
    delay = min(delay, policy.max_backoff_seconds)
    if delay > 0:
        time.sleep(delay)


def _dead(exc: DeadLetter) -> dict:
    return {"handoff": {"target": "F23", "reason": "dead_letter", "source_node": exc.node_key, "channel": ""}, "error": str(exc)}


def _safe(exc: Exception) -> str:
    return redact_prompt(str(exc))[:300]


def _schema(exc: ValidationError) -> str:
    err = exc.errors()[0]
    loc = ".".join(str(part) for part in err["loc"])
    if loc:
        return f"{loc}: {err['msg']}"[:300]
    return str(err["msg"])[:300]


def _bind_saved_steps(graph: dict):
    spec = graph.get("spec") or {}
    if spec.get("key") != "f1_lead_capture":
        return None
    from northcrest_workflows.f1.node import use_saved_steps
    from northcrest_workflows.spec import WorkflowSpec, WorkflowSpecAdapter

    steps = WorkflowSpecAdapter().load_steps(WorkflowSpec.model_validate(spec))
    return use_saved_steps(steps)


def _driving_graph(graph: dict) -> dict:
    spec = graph.get("spec") or {}
    if spec.get("key") != "f1_lead_capture":
        return graph
    return {**graph, "nodes": [{"instance_key": "lead", "node_key": "F1", "config": {}}], "edges": []}


def _require_modules(dsn: str, tenant_id: str, graph: dict) -> None:
    keys = [str(node["node_key"]) for node in graph["nodes"] if is_module(str(node["node_key"]))]
    if not keys:
        return
    with tenant_connection(dsn, tenant_id) as conn:
        for key in keys:
            require_enabled(conn, key)


def _key(value: str) -> str:
    cleaned = str(value or "").strip()
    if not cleaned or len(cleaned) > 200:
        raise WorkflowRejected("idempotency_key must be 1–200 characters")
    return cleaned


def _actor(value: str) -> str | None:
    try:
        return str(UUID(value))
    except ValueError:
        return None
