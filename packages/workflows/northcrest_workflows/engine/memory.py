"""In-memory ports. Tests and the scenario harness use them; "restarting" is building a new Engine over the same store."""

import copy
import itertools
from datetime import datetime


class MemoryStore:
    def __init__(self) -> None:
        self.runs: dict[str, dict] = {}
        self.steps: dict[tuple[str, str], dict] = {}
        self.approvals: dict[str, dict] = {}
        self.paused: set[str] = set()
        self._ids = itertools.count(1)

    def create_run(self, workflow_key: str, idem: str, payload: dict, dry_run: bool) -> tuple[dict, bool]:
        for run in self.runs.values():
            if run["idempotency_key"] == idem:
                return copy.deepcopy(run), False
        run = {
            "id": f"run{next(self._ids)}",
            "workflow_key": workflow_key,
            "idempotency_key": idem,
            "status": "running",
            "cursor": 0,
            "payload": copy.deepcopy(payload),
            "dry_run": dry_run,
            "error": "",
        }
        self.runs[run["id"]] = run
        return copy.deepcopy(run), True

    def get_run(self, run_id: str) -> dict:
        return copy.deepcopy(self.runs[run_id])

    def update_run(self, run_id: str, **fields) -> None:
        self.runs[run_id].update(copy.deepcopy(fields))

    def active_runs(self) -> list[dict]:
        return [copy.deepcopy(run) for run in self.runs.values() if run["status"] in ("running", "waiting", "paused")]

    def get_step(self, run_id: str, key: str) -> dict | None:
        row = self.steps.get((run_id, key))
        return copy.deepcopy(row) if row else None

    def save_step(self, run_id: str, key: str, **fields) -> dict:
        row = self.steps.setdefault(
            (run_id, key),
            {"run_id": run_id, "key": key, "status": "pending", "attempt": 0, "due_at": None, "output": {}, "error": "", "approval_id": None, "task_id": None},
        )
        row.update(copy.deepcopy(fields))
        return copy.deepcopy(row)

    def create_approval(self, run_id: str, step_key: str, payload: dict, payload_hash: str, expires_at: datetime, approvers: tuple[str, ...]) -> dict:
        row = {
            "id": f"appr{next(self._ids)}",
            "run_id": run_id,
            "step_key": step_key,
            "payload": copy.deepcopy(payload),
            "payload_hash": payload_hash,
            "status": "pending",
            "expires_at": expires_at,
            "approvers": tuple(approvers),
            "decided_by": "",
        }
        self.approvals[row["id"]] = row
        return copy.deepcopy(row)

    def get_approval(self, approval_id: str) -> dict:
        return copy.deepcopy(self.approvals[approval_id])

    def update_approval(self, approval_id: str, **fields) -> None:
        self.approvals[approval_id].update(copy.deepcopy(fields))

    def is_paused(self, workflow_key: str) -> bool:
        return workflow_key in self.paused

    def set_paused(self, workflow_key: str, paused: bool) -> None:
        (self.paused.add if paused else self.paused.discard)(workflow_key)


class MemoryTasks:
    def __init__(self) -> None:
        self.created: list[dict] = []

    def create(self, run: dict, step, due_at: datetime | None, idem_key: str, context: dict | None = None) -> str:
        for task in self.created:
            if task["idem_key"] == idem_key:
                return task["id"]
        task = {
            "id": f"task{len(self.created) + 1}",
            "role": step.role,
            "title": step.title or step.key,
            "due_at": due_at,
            "idem_key": idem_key,
            "run_id": run["id"],
            "step_key": step.key,
            "level": 0,
            "context": context or {},
            "history": [step.role],
        }
        self.created.append(task)
        return task["id"]

    def reassign(self, task_id: str, role: str, due_at: datetime | None, level: int, context: dict | None = None) -> None:
        task = next(item for item in self.created if item["id"] == task_id)
        task.update(role=role, due_at=due_at, level=level, context=context or {})
        task["history"].append(role)


class MemoryAudit:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def __call__(self, entry: dict) -> None:
        self.rows.append(entry)

    def events(self) -> list[str]:
        return [str((row.get("result") or {}).get("event")) for row in self.rows]
