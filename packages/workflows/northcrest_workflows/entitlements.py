"""Per-tenant module flags. Reads use the session tenant. Writes use the platform role."""

import psycopg
from psycopg import Connection, Error
from psycopg.rows import dict_row

from northcrest_workflows.errors import WorkflowNotFound, WorkflowRejected
from northcrest_workflows.modules import WorkflowModule, module_for, module_registry

_READ = """
SELECT module_key, enabled
FROM tenant_workflow_modules
"""

_UPSERT = """
INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled)
VALUES (%(tenant_id)s, %(module_key)s, %(enabled)s)
ON CONFLICT (tenant_id, module_key)
DO UPDATE SET enabled = EXCLUDED.enabled
RETURNING module_key, enabled
"""


def list_entitlements(conn: Connection) -> dict:
    flags = _flags(conn)
    return {"items": [_public(module, flags.get(module.key, False)) for module in module_registry().values()]}


def require_enabled(conn: Connection, module_key: str) -> dict:
    module = module_for(module_key)
    return module.accept(_flags(conn).get(module.key, False))


def set_entitlement(platform_dsn: str, tenant_id: str, module_key: str, enabled: bool) -> dict:
    module = module_for(module_key)
    try:
        with _platform(platform_dsn) as conn:
            row = conn.execute(_UPSERT, {"tenant_id": tenant_id, "module_key": module.key, "enabled": enabled}).fetchone()
            conn.commit()
    except Error as exc:
        raise _write_error(exc) from exc
    if row is None:
        raise WorkflowNotFound("Tenant not found")
    return _public(module, bool(row["enabled"]))


def _flags(conn: Connection) -> dict[str, bool]:
    rows = conn.execute(_READ).fetchall()
    return {str(row["module_key"]): bool(row["enabled"]) for row in rows}


def _public(module: WorkflowModule, enabled: bool) -> dict:
    return {
        "id": module.key,
        "name": module.name,
        "department": module.department,
        "summary": module.summary,
        "port": module.port,
        "image": module.image,
        "enabled": enabled,
    }


def _platform(dsn: str):
    return psycopg.connect(dsn, row_factory=dict_row)


def _write_error(exc: Error) -> Exception:
    if getattr(exc, "sqlstate", "") == "23503":
        return WorkflowNotFound("Tenant not found")
    return WorkflowRejected("Could not save the module setting")
