"""Postgres side of the engine. Every row is tenant-scoped by row-level security, so a run can never be read or moved across companies."""

import json
from datetime import datetime

from psycopg import Connection

_RUN = "id, workflow_key, idempotency_key, status, cursor, payload, dry_run, error"
_STEP = "step_key AS key, run_id, status, attempt, due_at, output, error, approval_id, task_id"
_APPR = "id, run_id, step_key, payload, payload_hash, status, expires_at, approvers, decided_by"
_JSON = {"payload", "output"}


def _plain(row: dict | None) -> dict:
    out = dict(row or {})
    for key, value in out.items():
        if key in ("id", "run_id", "approval_id", "task_id") and value is not None:
            out[key] = str(value)
    if "approvers" in out:
        out["approvers"] = tuple(out["approvers"])
    return out


class PostgresEngineStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def create_run(self, workflow_key: str, idem: str, payload: dict, dry_run: bool) -> tuple[dict, bool]:
        row = self._conn.execute(
            f"""
            INSERT INTO engine_runs (tenant_id, workflow_key, idempotency_key, payload, dry_run)
            VALUES (app_tenant(), %(wf)s, %(idem)s, %(payload)s, %(dry)s)
            ON CONFLICT (tenant_id, idempotency_key) DO NOTHING RETURNING {_RUN}
            """,
            {"wf": workflow_key, "idem": idem, "payload": json.dumps(payload, default=str), "dry": dry_run},
        ).fetchone()
        if row is not None:
            return _plain(row), True
        return _plain(self._conn.execute(f"SELECT {_RUN} FROM engine_runs WHERE idempotency_key = %(idem)s", {"idem": idem}).fetchone()), False

    def get_run(self, run_id: str) -> dict:
        return _plain(self._conn.execute(f"SELECT {_RUN} FROM engine_runs WHERE id = %(id)s", {"id": run_id}).fetchone())

    def update_run(self, run_id: str, **fields) -> None:
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        values = {name: (json.dumps(value, default=str) if name in _JSON else value) for name, value in fields.items()}
        self._conn.execute(f"UPDATE engine_runs SET {sets} WHERE id = %(id)s", {**values, "id": run_id})

    def active_runs(self) -> list[dict]:
        rows = self._conn.execute(f"SELECT {_RUN} FROM engine_runs WHERE status IN ('running', 'waiting', 'paused') ORDER BY created_at").fetchall()
        return [_plain(row) for row in rows]

    def get_step(self, run_id: str, key: str) -> dict | None:
        row = self._conn.execute(f"SELECT {_STEP} FROM engine_steps WHERE run_id = %(r)s AND step_key = %(k)s", {"r": run_id, "k": key}).fetchone()
        return _plain(row) if row else None

    def save_step(self, run_id: str, key: str, **fields) -> dict:
        self._conn.execute(
            "INSERT INTO engine_steps (tenant_id, run_id, step_key) VALUES (app_tenant(), %(r)s, %(k)s) ON CONFLICT (run_id, step_key) DO NOTHING",
            {"r": run_id, "k": key},
        )
        if fields:
            sets = ", ".join(f"{name} = %({name})s" for name in fields)
            values = {name: (json.dumps(value, default=str) if name in _JSON else value) for name, value in fields.items()}
            self._conn.execute(f"UPDATE engine_steps SET {sets} WHERE run_id = %(r)s AND step_key = %(k)s", {**values, "r": run_id, "k": key})
        return self.get_step(run_id, key) or {}

    def create_approval(self, run_id: str, step_key: str, payload: dict, payload_hash: str, expires_at: datetime, approvers: tuple[str, ...]) -> dict:
        row = self._conn.execute(
            f"""
            INSERT INTO engine_approvals (tenant_id, run_id, step_key, payload, payload_hash, expires_at, approvers)
            VALUES (app_tenant(), %(r)s, %(k)s, %(p)s, %(h)s, %(e)s, %(a)s) RETURNING {_APPR}
            """,
            {"r": run_id, "k": step_key, "p": json.dumps(payload, default=str), "h": payload_hash, "e": expires_at, "a": list(approvers)},
        ).fetchone()
        return _plain(row)

    def get_approval(self, approval_id: str) -> dict:
        row = self._conn.execute(f"SELECT {_APPR} FROM engine_approvals WHERE id = %(id)s", {"id": approval_id}).fetchone()
        if row is None:
            raise KeyError(approval_id)
        return _plain(row)

    def update_approval(self, approval_id: str, **fields) -> None:
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(f"UPDATE engine_approvals SET {sets} WHERE id = %(id)s", {**fields, "id": approval_id})

    def is_paused(self, workflow_key: str) -> bool:
        row = self._conn.execute("SELECT paused FROM engine_switches WHERE workflow_key = %(k)s", {"k": workflow_key}).fetchone()
        return bool(row and row["paused"])

    def set_paused(self, workflow_key: str, paused: bool) -> None:
        self._conn.execute(
            """
            INSERT INTO engine_switches (tenant_id, workflow_key, paused) VALUES (app_tenant(), %(k)s, %(p)s)
            ON CONFLICT (tenant_id, workflow_key) DO UPDATE SET paused = EXCLUDED.paused, updated_at = now()
            """,
            {"k": workflow_key, "p": paused},
        )


class PostgresEngineTasks:
    """A human_only step becomes a row in the same tasks table the desk already shows, assigned to a role."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def create(self, run: dict, step, due_at: datetime | None, idem_key: str, context: dict | None = None) -> str:
        row = self._conn.execute(
            """
            INSERT INTO tasks (tenant_id, title, due_at, assigned_role, sla_due_at, run_id, step_key, idem_key, context)
            VALUES (app_tenant(), %(title)s, %(due)s, %(role)s, %(due)s, %(run)s, %(step)s, %(idem)s, %(ctx)s)
            ON CONFLICT (tenant_id, idem_key) WHERE idem_key IS NOT NULL DO UPDATE SET idem_key = EXCLUDED.idem_key RETURNING id
            """,
            {
                "title": (step.title or step.key)[:200],
                "due": due_at,
                "role": step.role,
                "run": run["id"],
                "step": step.key,
                "idem": idem_key,
                "ctx": json.dumps({"workflow": run["workflow_key"], **(context or {})}, default=str),
            },
        ).fetchone()
        return str(row["id"])

    def reassign(self, task_id: str, role: str, due_at: datetime | None, level: int, context: dict | None = None) -> None:
        self._conn.execute(
            "UPDATE tasks SET assigned_role = %(role)s, sla_due_at = %(due)s, due_at = %(due)s, escalation_level = %(level)s, "
            "context = context || %(ctx)s WHERE id = %(id)s",
            {"role": role, "due": due_at, "level": level, "ctx": json.dumps(context or {}, default=str), "id": task_id},
        )
