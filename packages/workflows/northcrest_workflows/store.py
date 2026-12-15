"""Workflow rows. Tenant id comes from app_tenant(), never from the caller."""

import base64
import json

from psycopg import Connection

from northcrest_workflows.errors import WorkflowConflict, WorkflowNotFound, WorkflowRejected
from northcrest_workflows.registry import NodeRegistry
from northcrest_workflows.spec import WorkflowSpec, content_hash, spec_from_instances


class WorkflowStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def sync(self, registry: NodeRegistry) -> None:
        for node in registry.all():
            schemas = node.published_schemas()
            self._conn.execute(_UPSERT_NODE, _node_params(node, schemas))

    def list_definitions(self) -> list[dict]:
        rows = self._conn.execute(_LIST_NODES).fetchall()
        return [_public_node(dict(row)) for row in rows]

    def list_workflows(self, limit: int, cursor: str | None) -> dict:
        stamp, ident = _cursor(cursor)
        rows = self._conn.execute(_LIST_FLOWS, {"limit": limit + 1, "stamp": stamp, "ident": ident}).fetchall()
        page, nxt = _page([dict(row) for row in rows], limit)
        return {"items": [_summary(row) for row in page], "next_cursor": nxt}

    def get_workflow(self, workflow_id: str) -> dict:
        row = self._one(_GET_FLOW, {"id": workflow_id})
        return self._graph(dict(row))

    def insert_workflow(self, name: str, nodes: list[dict], edges: list[dict], actor: str) -> dict:
        row = self._conn.execute(_INSERT_FLOW, {"name": _name(name), "actor": actor}).fetchone()
        workflow_id = str(row["id"])
        self._replace(workflow_id, nodes, edges)
        return self.get_workflow(workflow_id)

    def update_workflow(self, workflow_id: str, name: str, nodes: list[dict], edges: list[dict]) -> dict:
        current = self.get_workflow(workflow_id)
        if current["status"] == "active":
            raise WorkflowRejected("Deactivate the workflow before editing it")
        self.replace_graph(workflow_id, name, nodes, edges)
        return self.get_workflow(workflow_id)

    def replace_graph(self, workflow_id: str, name: str, nodes: list[dict], edges: list[dict]) -> None:
        self._conn.execute(_RENAME, {"id": workflow_id, "name": _name(name)})
        self._replace(workflow_id, nodes, edges)

    def write_next_spec(self, workflow_id: str, spec: WorkflowSpec, base_version: int, actor: str) -> None:
        self._lock(workflow_id)
        current = self._latest_version(workflow_id)
        if current != base_version:
            raise WorkflowConflict(current)
        self._conn.execute(
            _INSERT_SPEC,
            {
                "id": workflow_id,
                "version": current + 1,
                "hash": content_hash(spec),
                "spec": json.dumps(spec.model_dump(mode="json")),
                "actor": actor or None,
            },
        )

    def list_versions(self, workflow_id: str) -> dict:
        self.get_workflow(workflow_id)
        rows = self._conn.execute(_LIST_SPECS, {"id": workflow_id}).fetchall()
        return {"items": [_version(dict(row)) for row in rows]}

    def spec_at(self, workflow_id: str, version: int) -> WorkflowSpec:
        row = self._conn.execute(_SPEC_AT, {"id": workflow_id, "version": version}).fetchone()
        if row is None:
            raise WorkflowNotFound("That version is not on this workflow")
        return WorkflowSpec.model_validate(row["spec"])

    def set_status(self, workflow_id: str, status: str) -> dict:
        row = self._conn.execute(_STATUS, {"id": workflow_id, "status": status}).fetchone()
        if row is None:
            raise WorkflowNotFound("Workflow not found")
        return self.get_workflow(workflow_id)

    def soft_delete(self, workflow_id: str) -> None:
        row = self._conn.execute(_DELETE_FLOW, {"id": workflow_id}).fetchone()
        if row is None:
            raise WorkflowNotFound("Workflow not found")
        self._conn.execute(_DELETE_NODES, {"id": workflow_id})
        self._conn.execute(_DELETE_EDGES, {"id": workflow_id})

    def claim_run(self, workflow_id: str, key: str, payload: dict, actor: str) -> tuple[dict, bool]:
        stored = _redact(payload)
        row = self._conn.execute(
            _INSERT_RUN,
            {"workflow_id": workflow_id, "key": key, "payload": json.dumps(stored), "actor": actor},
        ).fetchone()
        if row is not None:
            return dict(row), True
        existing = self._conn.execute(_FIND_RUN, {"key": key}).fetchone()
        if existing is None:
            raise WorkflowRejected("Could not store the run")
        return dict(existing), False

    def add_step(
        self,
        run_id: str,
        position: int,
        instance_key: str,
        node_key: str,
        status: str,
        attempt: int,
        payload: dict,
        output: dict,
        error: str,
    ) -> None:
        self._conn.execute(
            _INSERT_STEP,
            {
                "run_id": run_id,
                "position": position,
                "instance_key": instance_key,
                "node_key": node_key,
                "status": status,
                "attempt": attempt,
                "payload": json.dumps(_redact(payload)),
                "output": json.dumps(output),
                "error": error[:500],
            },
        )

    def finish_run(self, run_id: str, status: str, output: dict, error: str, handoff: str) -> None:
        self._conn.execute(
            _FINISH_RUN,
            {"id": run_id, "status": status, "output": json.dumps(output), "error": error[:500], "handoff": handoff},
        )

    def get_run(self, run_id: str) -> dict:
        row = self._one(_GET_RUN, {"id": run_id}, "Run not found")
        return _public_run(dict(row))

    def latest_run(self, workflow_id: str) -> dict | None:
        self.get_workflow(workflow_id)
        row = self._conn.execute(_LATEST_RUN, {"id": workflow_id}).fetchone()
        if row is None:
            return None
        run = _public_run(dict(row))
        run["steps"] = self.list_steps(str(run["id"]))
        return run

    def list_runs(self, workflow_id: str, limit: int, cursor: str | None) -> dict:
        self.get_workflow(workflow_id)
        stamp, ident = _cursor(cursor)
        rows = self._conn.execute(
            _LIST_RUNS,
            {"workflow_id": workflow_id, "limit": limit + 1, "stamp": stamp, "ident": ident},
        ).fetchall()
        page, nxt = _page([dict(row) for row in rows], limit)
        return {"items": [_public_run(row) for row in page], "next_cursor": nxt}

    def list_steps(self, run_id: str) -> list[dict]:
        self.get_run(run_id)
        rows = self._conn.execute(_LIST_STEPS, {"id": run_id}).fetchall()
        return [_public_step(dict(row)) for row in rows]

    def _graph(self, row: dict) -> dict:
        nodes = self._conn.execute(_NODES, {"id": row["id"]}).fetchall()
        edges = self._conn.execute(_EDGES, {"id": row["id"]}).fetchall()
        graph = {
            "id": str(row["id"]),
            "name": row["name"],
            "status": row["status"],
            "revision": int(row["revision"]),
            "nodes": [_public_instance(dict(item)) for item in nodes],
            "edges": [_public_edge(dict(item)) for item in edges],
            "updated_at": row["updated_at"],
        }
        return self._with_spec(graph)

    def _replace(self, workflow_id: str, nodes: list[dict], edges: list[dict]) -> None:
        self._conn.execute(_DELETE_NODES, {"id": workflow_id})
        self._conn.execute(_DELETE_EDGES, {"id": workflow_id})
        for node in nodes:
            self._conn.execute(_INSERT_NODE, _instance_params(workflow_id, node))
        for edge in edges:
            self._conn.execute(_INSERT_EDGE, {"id": workflow_id, "source": edge["source_key"], "target": edge["target_key"]})

    def _with_spec(self, graph: dict) -> dict:
        row = self._conn.execute(_LATEST_SPEC, {"id": graph["id"]}).fetchone()
        if row is None:
            graph["version"] = 0
            graph["content_hash"] = ""
            graph["spec"] = spec_from_instances(graph["name"], graph["nodes"], graph["edges"]).model_dump(mode="json")
            return graph
        graph["version"] = int(row["version"])
        graph["content_hash"] = row["content_hash"]
        graph["spec"] = row["spec"]
        return graph

    def _lock(self, workflow_id: str) -> None:
        row = self._conn.execute(_LOCK_FLOW, {"id": workflow_id}).fetchone()
        if row is None:
            raise WorkflowNotFound("Workflow not found")

    def _latest_version(self, workflow_id: str) -> int:
        row = self._conn.execute(_LATEST_SPEC, {"id": workflow_id}).fetchone()
        if row is None:
            return 0
        return int(row["version"])

    def _one(self, sql: str, params: dict, missing: str = "Workflow not found") -> dict:
        row = self._conn.execute(sql, params).fetchone()
        if row is None:
            raise WorkflowNotFound(missing)
        return row


def _node_params(node, schemas: dict) -> dict:
    return {
        "key": node.id,
        "name": node.name[:160],
        "version": node.version,
        "department": node.department[:120],
        "summary": node.summary[:500],
        "runnable": node.runnable,
        "input_schema": json.dumps(schemas["input"]),
        "output_schema": json.dumps(schemas["output"]),
        "config_schema": json.dumps(schemas["config"]),
        "failure": json.dumps(node.failure.model_dump()),
        "ports": list(node.ports),
        "handoffs": list(node.handoffs),
    }


def _instance_params(workflow_id: str, node: dict) -> dict:
    return {
        "id": workflow_id,
        "instance_key": node["instance_key"],
        "node_key": node["node_key"],
        "config": json.dumps(node.get("config") or {}),
        "x": float(node.get("position_x") or 0),
        "y": float(node.get("position_y") or 0),
    }


def _public_node(row: dict) -> dict:
    return {
        "id": row["node_key"],
        "name": row["name"],
        "version": row["version"],
        "department": row["department"],
        "summary": row["summary"],
        "runnable": bool(row["runnable"]),
        "ports": list(row["ports"] or []),
        "handoffs": list(row["handoffs"] or []),
        "input_schema": row["input_schema"],
        "output_schema": row["output_schema"],
        "config_schema": row["config_schema"],
        "failure_policy": row["failure_policy"],
    }


def _summary(row: dict) -> dict:
    return {"id": str(row["id"]), "name": row["name"], "status": row["status"], "revision": int(row["revision"]), "updated_at": row["updated_at"]}


def _public_instance(row: dict) -> dict:
    return {
        "instance_key": row["instance_key"],
        "node_key": row["node_key"],
        "config": row["config"],
        "position_x": row["position_x"],
        "position_y": row["position_y"],
    }


def _public_edge(row: dict) -> dict:
    return {"source_key": row["source_key"], "target_key": row["target_key"]}


def _version(row: dict) -> dict:
    return {"version": int(row["version"]), "content_hash": row["content_hash"], "created_at": row["created_at"]}


def _public_run(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "workflow_id": str(row["workflow_id"]),
        "idempotency_key": row["idempotency_key"],
        "status": row["status"],
        "input": row["input"],
        "output": row["output"],
        "error": row["error"],
        "handoff_target": row["handoff_target"],
        "created_at": row["created_at"],
        "finished_at": row["finished_at"],
    }


def _public_step(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "position": int(row["position"]),
        "instance_key": row["instance_key"],
        "node_key": row["node_key"],
        "status": row["status"],
        "attempt": int(row["attempt"]),
        "input": row["input"],
        "output": row["output"],
        "error": row["error"],
        "created_at": row["created_at"],
    }


def _name(value: str) -> str:
    cleaned = " ".join(str(value or "").split())
    if not cleaned or len(cleaned) > 120:
        raise WorkflowRejected("Name must be 1–120 characters")
    return cleaned


def _redact(payload: dict) -> dict:
    clone = dict(payload)
    if clone.get("webhook_secret"):
        clone["webhook_secret"] = "[redacted]"
    return clone


def _cursor(cursor: str | None) -> tuple[str | None, str | None]:
    if not cursor:
        return None, None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        stamp, ident = raw.split("|", 1)
    except (ValueError, UnicodeError):
        raise WorkflowRejected("cursor is not valid") from None
    return stamp, ident


def encode_cursor(row: dict) -> str:
    raw = f"{row['created_at'].isoformat()}|{row['id']}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _page(rows: list[dict], limit: int) -> tuple[list[dict], str | None]:
    if len(rows) <= limit:
        return rows, None
    kept = rows[:limit]
    return kept, encode_cursor(kept[-1])


_UPSERT_NODE = """
INSERT INTO workflow_node_definitions (
  tenant_id, node_key, name, version, department, summary, runnable,
  input_schema, output_schema, config_schema, failure_policy, ports, handoffs
)
VALUES (
  app_tenant(), %(key)s, %(name)s, %(version)s, %(department)s, %(summary)s, %(runnable)s,
  %(input_schema)s::jsonb, %(output_schema)s::jsonb, %(config_schema)s::jsonb, %(failure)s::jsonb,
  %(ports)s, %(handoffs)s
)
ON CONFLICT (tenant_id, node_key) WHERE deleted_at IS NULL
DO UPDATE SET
  name = EXCLUDED.name,
  version = EXCLUDED.version,
  department = EXCLUDED.department,
  summary = EXCLUDED.summary,
  runnable = EXCLUDED.runnable,
  input_schema = EXCLUDED.input_schema,
  output_schema = EXCLUDED.output_schema,
  config_schema = EXCLUDED.config_schema,
  failure_policy = EXCLUDED.failure_policy,
  ports = EXCLUDED.ports,
  handoffs = EXCLUDED.handoffs
"""

_LIST_NODES = """
SELECT node_key, name, version, department, summary, runnable, ports, handoffs,
       input_schema, output_schema, config_schema, failure_policy
FROM workflow_node_definitions
WHERE deleted_at IS NULL
ORDER BY node_key
"""

_LIST_FLOWS = """
SELECT id, name, status, revision, updated_at, created_at
FROM tenant_workflows
WHERE deleted_at IS NULL
  AND (
    %(stamp)s::timestamptz IS NULL
    OR (created_at, id) < (%(stamp)s::timestamptz, %(ident)s::uuid)
  )
ORDER BY created_at DESC, id DESC
LIMIT %(limit)s
"""

_GET_FLOW = "SELECT id, name, status, revision, updated_at FROM tenant_workflows WHERE id = %(id)s AND deleted_at IS NULL"

_INSERT_FLOW = """
INSERT INTO tenant_workflows (tenant_id, name, created_by)
VALUES (app_tenant(), %(name)s, %(actor)s)
RETURNING id
"""

_RENAME = "UPDATE tenant_workflows SET name = %(name)s, revision = revision + 1 WHERE id = %(id)s AND deleted_at IS NULL"

_STATUS = """
UPDATE tenant_workflows SET status = %(status)s
WHERE id = %(id)s AND deleted_at IS NULL
RETURNING id
"""

_DELETE_FLOW = "UPDATE tenant_workflows SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL RETURNING id"
_DELETE_NODES = "UPDATE workflow_node_instances SET deleted_at = now() WHERE workflow_id = %(id)s AND deleted_at IS NULL"
_DELETE_EDGES = "UPDATE workflow_edges SET deleted_at = now() WHERE workflow_id = %(id)s AND deleted_at IS NULL"

_NODES = """
SELECT instance_key, node_key, config, position_x, position_y
FROM workflow_node_instances
WHERE workflow_id = %(id)s AND deleted_at IS NULL
ORDER BY created_at, instance_key
"""

_EDGES = """
SELECT source_key, target_key FROM workflow_edges
WHERE workflow_id = %(id)s AND deleted_at IS NULL
ORDER BY created_at
"""

_INSERT_NODE = """
INSERT INTO workflow_node_instances (tenant_id, workflow_id, instance_key, node_key, config, position_x, position_y)
VALUES (app_tenant(), %(id)s, %(instance_key)s, %(node_key)s, %(config)s::jsonb, %(x)s, %(y)s)
"""

_INSERT_EDGE = """
INSERT INTO workflow_edges (tenant_id, workflow_id, source_key, target_key)
VALUES (app_tenant(), %(id)s, %(source)s, %(target)s)
"""

_LOCK_FLOW = "SELECT id FROM tenant_workflows WHERE id = %(id)s AND deleted_at IS NULL FOR UPDATE"

_LATEST_SPEC = """
SELECT version, content_hash, spec
FROM workflow_spec_versions
WHERE workflow_id = %(id)s AND deleted_at IS NULL
ORDER BY version DESC
LIMIT 1
"""

_LIST_SPECS = """
SELECT version, content_hash, created_at
FROM workflow_spec_versions
WHERE workflow_id = %(id)s AND deleted_at IS NULL
ORDER BY version DESC
LIMIT 50
"""

_SPEC_AT = """
SELECT spec FROM workflow_spec_versions
WHERE workflow_id = %(id)s AND version = %(version)s AND deleted_at IS NULL
"""

_INSERT_SPEC = """
INSERT INTO workflow_spec_versions (tenant_id, workflow_id, version, content_hash, spec, created_by)
VALUES (app_tenant(), %(id)s, %(version)s, %(hash)s, %(spec)s::jsonb, %(actor)s)
"""

_INSERT_RUN = """
INSERT INTO workflow_runs (tenant_id, workflow_id, idempotency_key, status, input, requested_by)
VALUES (app_tenant(), %(workflow_id)s, %(key)s, 'running', %(payload)s::jsonb, %(actor)s)
ON CONFLICT (tenant_id, idempotency_key) WHERE deleted_at IS NULL
DO NOTHING
RETURNING id, workflow_id, idempotency_key, status, input, output, error, handoff_target, created_at, finished_at
"""

_FIND_RUN = """
SELECT id, workflow_id, idempotency_key, status, input, output, error, handoff_target, created_at, finished_at
FROM workflow_runs
WHERE idempotency_key = %(key)s AND deleted_at IS NULL
"""

_INSERT_STEP = """
INSERT INTO workflow_run_steps (
  tenant_id, run_id, position, instance_key, node_key, status, attempt, input, output, error, finished_at
)
VALUES (
  app_tenant(), %(run_id)s, %(position)s, %(instance_key)s, %(node_key)s, %(status)s, %(attempt)s,
  %(payload)s::jsonb, %(output)s::jsonb, %(error)s, now()
)
"""

_FINISH_RUN = """
UPDATE workflow_runs
SET status = %(status)s, output = %(output)s::jsonb, error = %(error)s, handoff_target = %(handoff)s, finished_at = now()
WHERE id = %(id)s AND deleted_at IS NULL
"""

_GET_RUN = """
SELECT id, workflow_id, idempotency_key, status, input, output, error, handoff_target, created_at, finished_at
FROM workflow_runs
WHERE id = %(id)s AND deleted_at IS NULL
"""

_LATEST_RUN = """
SELECT id, workflow_id, idempotency_key, status, input, output, error, handoff_target, created_at, finished_at
FROM workflow_runs
WHERE workflow_id = %(id)s AND deleted_at IS NULL
ORDER BY created_at DESC, id DESC
LIMIT 1
"""

_LIST_RUNS = """
SELECT id, workflow_id, idempotency_key, status, input, output, error, handoff_target, created_at, finished_at
FROM workflow_runs
WHERE workflow_id = %(workflow_id)s AND deleted_at IS NULL
  AND (
    %(stamp)s::timestamptz IS NULL
    OR (created_at, id) < (%(stamp)s::timestamptz, %(ident)s::uuid)
  )
ORDER BY created_at DESC, id DESC
LIMIT %(limit)s
"""

_LIST_STEPS = """
SELECT id, position, instance_key, node_key, status, attempt, input, output, error, created_at
FROM workflow_run_steps
WHERE run_id = %(id)s AND deleted_at IS NULL
ORDER BY position, attempt
"""
