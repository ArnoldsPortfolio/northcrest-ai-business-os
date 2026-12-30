"""The engine: walks a workflow one step at a time, keeps its place in the store, and stops at anything a person must decide.

Rules it never bends:
- A step runs at most once per key. After a crash, a step already marked done is skipped; a half-done one is retried with the same key.
- An approval that expires is a REJECTION. Nothing is ever approved by waiting.
- A changed payload has a new hash, so the old approval is void and a new one is asked for.
- A paused workflow stops before its next step. Dry-run logs what would happen and sends nothing.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from northcrest_workflows.engine.definition import DEFAULT_GATE_SECONDS, Step, Workflow
from northcrest_workflows.errors import WorkflowForbidden, WorkflowNotFound, WorkflowRejected

log = logging.getLogger("northcrest.workflows.engine")
ACTIVE = ("running", "waiting", "paused")
# The action ledger has a fixed list of states. Each engine event maps onto one, and the true event name rides in result.event.
_STATE = {
    "created": "created",
    "step_started": "running",
    "step_done": "completed",
    "step_failed": "failed",
    "retry_scheduled": "failed",
    "awaiting_approval": "awaiting_approval",
    "approved": "approved",
    "rejected": "rejected",
    "expired": "expired",
    "task_created": "queued",
    "waiting": "queued",
    "paused": "queued",
    "resumed": "running",
    "would_run": "completed",
    "duplicate_trigger": "canceled",
    "payload_edited": "partial",
    "approval_superseded": "canceled",
    "compensated": "completed",
    "compensation_failed": "failed",
    "escalated": "queued",
    "skipped": "queued",
    "escalation_exhausted": "failed",
    "run_done": "completed",
    "run_failed": "failed",
    "run_rejected": "rejected",
}


@dataclass(frozen=True)
class StepContext:
    """What a handler is given. Use idem_key to make an outside call safe to repeat."""

    run_id: str
    step_key: str
    idem_key: str
    payload: dict
    attempt: int
    undo: bool = False
    outputs: dict | None = None  # what earlier steps returned, by step key


Handler = Callable[[StepContext], dict | None]


def payload_hash(step_key: str, payload: dict) -> str:
    return hashlib.sha256(json.dumps({"step": step_key, "payload": payload}, sort_keys=True, default=str).encode()).hexdigest()


class Engine:
    def __init__(
        self,
        store,
        handlers: dict[str, Handler],
        tasks,
        audit: Callable[[dict], None],
        policy=None,
        now: Callable[[], datetime] | None = None,
        context: Callable[[dict], dict] | None = None,
    ) -> None:
        self._context = context
        self._store = store
        self._handlers = handlers
        self._tasks = tasks
        self._audit_sink = audit
        self._policy = policy
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._defs: dict[str, Workflow] = {}

    def register(self, workflow: Workflow) -> None:
        self._defs[workflow.key] = workflow

    # --- entry points -------------------------------------------------------------------------------------------------------------

    def start(self, workflow_key: str, trigger_key: str, payload: dict, dry_run: bool = False) -> dict:
        """One trigger, one run. The same trigger again returns the run that already exists."""
        self._wf(workflow_key)
        run, created = self._store.create_run(workflow_key, f"{workflow_key}:{trigger_key}", payload, dry_run)
        self._event(run, None, "created" if created else "duplicate_trigger", {"dry_run": dry_run})
        return self.advance(run["id"]) if created else run

    def advance(self, run_id: str) -> dict:
        """Move a run as far as it can go. Safe to call at any time and any number of times, including after a restart."""
        run = self._store.get_run(run_id)
        while run["status"] in ACTIVE:
            if self._held(run):
                break
            wf = self._wf(run["workflow_key"])
            if run["cursor"] >= len(wf.steps):
                self._store.update_run(run_id, status="succeeded")
                self._event(run, None, "run_done", {})
                run = self._store.get_run(run_id)
                break
            go = self._do(run, wf, wf.steps[run["cursor"]])
            run = self._store.get_run(run_id)
            if not go:
                break
        return self._store.get_run(run_id)

    def resume_all(self) -> int:
        """Called on startup and on a timer: pick up every unfinished run. Returns how many were looked at."""
        runs = self._store.active_runs()
        for run in runs:
            self.advance(run["id"])
        return len(runs)

    def pause(self, workflow_key: str) -> None:
        self._store.set_paused(workflow_key, True)

    def unpause(self, workflow_key: str) -> None:
        self._store.set_paused(workflow_key, False)
        self.resume_all()

    def edit_payload(self, run_id: str, payload: dict) -> dict:
        """A person changed the details. A pending or given approval no longer matches, so the gate will ask again."""
        run = self._store.get_run(run_id)
        if run["status"] not in ACTIVE:
            raise WorkflowRejected("This run is finished")
        self._store.update_run(run_id, payload=payload)
        self._event(run, None, "payload_edited", {})
        return self.advance(run_id)

    def decide(self, approval_id: str, approved: bool, user_id: str, role: str, seen_hash: str = "") -> dict:
        """A person answers an approval. The hash they saw must still be the hash on file."""
        try:
            appr = self._store.get_approval(approval_id)
        except KeyError:
            raise WorkflowNotFound() from None
        run = self._store.get_run(appr["run_id"])
        if role not in appr["approvers"]:
            raise WorkflowForbidden("Your role cannot answer this approval")
        if appr["status"] in ("superseded", "expired"):
            raise WorkflowRejected("This approval is no longer open. Look for the newer one.")
        if appr["status"] != "pending":
            return run
        if self._now() >= appr["expires_at"]:
            self.advance(run["id"])  # the gate sees the expiry and rejects
            raise WorkflowRejected("This approval expired. It counts as rejected.")
        if (seen_hash and seen_hash != appr["payload_hash"]) or payload_hash(appr["step_key"], run["payload"]) != appr["payload_hash"]:
            raise WorkflowRejected("This changed after it was shown. It needs a fresh approval.")
        self._store.update_approval(approval_id, status="approved" if approved else "rejected", decided_by=user_id)
        self._event(run, appr["step_key"], "approved" if approved else "rejected", {"by": user_id, "role": role})
        return self.advance(run["id"])

    def complete_task(self, run_id: str, step_key: str, user_id: str) -> dict:
        """A person finished the work a human_only step handed them."""
        run = self._store.get_run(run_id)
        row = self._store.get_step(run_id, step_key)
        if row is None or row["status"] != "waiting" or not row.get("task_id"):
            raise WorkflowRejected("No open task for that step")
        self._done(run, step_key, {"completed_by": user_id, "task_id": row["task_id"]})
        return self.advance(run_id)

    # --- steps --------------------------------------------------------------------------------------------------------------------

    def _do(self, run: dict, wf: Workflow, step: Step) -> bool:
        """Returns True when the run may go on to the next step right now."""
        if step.type in ("auto", "notify"):
            return self._act(run, step)
        if step.type == "approval_gate":
            return self._gate(run, step)
        if step.type == "human_only":
            return self._human(run, step)
        return self._wait(run, step)

    def _act(self, run: dict, step: Step) -> bool:
        row = self._store.get_step(run["id"], step.key) or self._store.save_step(run["id"], step.key)
        if row["status"] == "succeeded":
            return self._bump(run)
        if row["due_at"] and row["due_at"] > self._now():
            self._store.update_run(run["id"], status="waiting")
            return False
        if run["dry_run"]:
            self._event(run, step.key, "would_run", {"action": step.action, "type": step.type})
            return self._done(run, step.key, {"dry_run": True})
        attempt = row["attempt"] + 1
        key = f"{run['id']}:{step.key}"
        self._event(run, step.key, "step_started", {"attempt": attempt, "idem_key": key})
        try:
            out = self._handlers[step.action](StepContext(run["id"], step.key, key, run["payload"], attempt, outputs=self._outputs(run))) or {}
        except Exception as exc:
            return self._failed_attempt(run, step, attempt, str(exc)[:300])
        self._steer(run, out, step.key)
        return self._done(run, step.key, out, attempt)

    def _steer(self, run: dict, out: dict, by: str) -> None:
        """A handler may skip later steps that do not apply (`_skip`) or add facts a person should see at a gate (`_payload`)."""
        wf = self._wf(run["workflow_key"])
        for key in out.get("_skip") or []:
            row = self._store.get_step(run["id"], key)
            if key in {s.key for s in wf.steps} and (row is None or row["status"] != "succeeded"):
                self._store.save_step(run["id"], key, status="succeeded", output={"skipped": True})
                self._event(run, key, "skipped", {"by_step": by})
        if out.get("_payload"):
            self._store.update_run(run["id"], payload={**self._store.get_run(run["id"])["payload"], **out["_payload"]})

    def _outputs(self, run: dict) -> dict:
        wf = self._wf(run["workflow_key"])
        rows = {s.key: self._store.get_step(run["id"], s.key) for s in wf.steps}
        return {key: row["output"] for key, row in rows.items() if row is not None and row["status"] == "succeeded"}

    def _failed_attempt(self, run: dict, step: Step, attempt: int, error: str) -> bool:
        if attempt >= step.retry.max_attempts:
            self._store.save_step(run["id"], step.key, status="failed", attempt=attempt, error=error)
            self._event(run, step.key, "step_failed", {"attempt": attempt}, error)
            return self._end(run, "failed", f"{step.key}: {error}")
        wait = step.retry.backoff_seconds * (2 ** (attempt - 1))
        due = self._now() + timedelta(seconds=wait) if wait > 0 else None
        self._store.save_step(run["id"], step.key, status="retrying", attempt=attempt, due_at=due, error=error)
        self._event(run, step.key, "retry_scheduled", {"attempt": attempt, "wait_seconds": wait}, error)
        if due is not None:
            self._store.update_run(run["id"], status="waiting")
        return due is None

    def _wait(self, run: dict, step: Step) -> bool:
        row = self._store.get_step(run["id"], step.key)
        if row is not None and row["status"] == "succeeded":
            return self._bump(run)
        if run["dry_run"]:
            self._event(run, step.key, "would_run", {"type": "wait", "seconds": step.timeout_seconds})
            return self._done(run, step.key, {"dry_run": True})
        if row is None or row["due_at"] is None:
            due = self._now() + timedelta(seconds=step.timeout_seconds or 0)
            self._store.save_step(run["id"], step.key, status="waiting", due_at=due)
            self._event(run, step.key, "waiting", {"until": due.isoformat()})
            self._store.update_run(run["id"], status="waiting")
            return False
        if self._now() >= row["due_at"]:
            return self._done(run, step.key, {})
        return False

    def _human(self, run: dict, step: Step) -> bool:
        row = self._store.get_step(run["id"], step.key)
        if row is not None and row["status"] == "succeeded":
            return self._bump(run)
        if run["dry_run"]:
            self._event(run, step.key, "would_run", {"type": "human_only", "role": step.role})
            return self._done(run, step.key, {"dry_run": True})
        if row is None or not row.get("task_id"):
            due = self._now() + timedelta(seconds=step.timeout_seconds) if step.timeout_seconds else None
            task_id = self._tasks.create(run, step, due, f"{run['id']}:{step.key}", self._bundle(run))
            self._store.save_step(run["id"], step.key, status="waiting", task_id=task_id, due_at=due, output={"level": 0, "role": step.role})
            self._event(run, step.key, "task_created", {"role": step.role, "task_id": task_id})
        else:
            self._escalate(run, step, row)
        self._store.update_run(run["id"], status="waiting")
        return False

    def _escalate(self, run: dict, step: Step, row: dict) -> None:
        """The SLA ran out. Hand the task to the next role up, with a fresh bundle and a fresh clock. After the last role, say so once."""
        if not row["due_at"] or self._now() < row["due_at"] or row["output"].get("exhausted"):
            return
        ladder = (step.role, *step.escalate_to)
        level = int(row["output"].get("level", 0))
        if level + 1 >= len(ladder):
            self._store.save_step(run["id"], step.key, output={**row["output"], "exhausted": True})
            self._event(
                run, step.key, "escalation_exhausted", {"role": ladder[level], "task_id": row["task_id"]}, "Nobody answered by the last role's deadline"
            )
            return
        due = self._now() + timedelta(seconds=step.timeout_seconds or 0)
        self._tasks.reassign(row["task_id"], ladder[level + 1], due, level + 1, self._bundle(run))
        self._store.save_step(run["id"], step.key, due_at=due, output={"level": level + 1, "role": ladder[level + 1]})
        self._event(run, step.key, "escalated", {"from": ladder[level], "to": ladder[level + 1], "level": level + 1, "task_id": row["task_id"]})

    def _bundle(self, run: dict) -> dict:
        """Everything the next person needs so they do not have to ask: the customer, what was said, and what agents already did."""
        if self._context is None:
            return {}
        try:
            return self._context({**run, "outputs": self._outputs(run)})
        except Exception:
            log.exception("escalation context failed run=%s", run["id"])
            return {"error": "The history could not be loaded. Open the customer record."}

    def _gate(self, run: dict, step: Step) -> bool:
        row = self._store.get_step(run["id"], step.key)
        if row is not None and row["status"] == "succeeded":
            return self._bump(run)
        if run["dry_run"]:
            self._event(run, step.key, "would_run", {"type": "approval_gate", "action": step.action})
            return self._done(run, step.key, {"dry_run": True})
        current = payload_hash(step.key, run["payload"])
        appr = self._store.get_approval(row["approval_id"]) if row and row.get("approval_id") else None
        if appr is not None and appr["status"] in ("pending", "approved") and appr["payload_hash"] != current:
            self._store.update_approval(appr["id"], status="superseded")
            self._event(run, step.key, "approval_superseded", {"approval_id": appr["id"]})
            appr = None
        if appr is None:
            return self._ask(run, step, current)
        return self._answer(run, step, appr)

    def _ask(self, run: dict, step: Step, current: str) -> bool:
        if self._policy is not None:
            decision = self._policy(step, run)
            if decision == "deny":
                self._event(run, step.key, "rejected", {"why": "policy denied"}, "The policy engine does not allow this action")
                return self._end(run, "rejected", f"{step.key}: not allowed")
        expires = self._now() + timedelta(seconds=step.timeout_seconds or DEFAULT_GATE_SECONDS)
        appr = self._store.create_approval(run["id"], step.key, run["payload"], current, expires, step.approvers)
        self._store.save_step(run["id"], step.key, status="waiting", approval_id=appr["id"])
        self._store.update_run(run["id"], status="waiting")
        self._event(run, step.key, "awaiting_approval", {"approval_id": appr["id"], "hash": current, "expires_at": expires.isoformat()})
        return False

    def _answer(self, run: dict, step: Step, appr: dict) -> bool:
        if appr["status"] == "approved":
            if payload_hash(step.key, appr["payload"]) != appr["payload_hash"]:
                self._store.update_approval(appr["id"], status="rejected")
                self._event(run, step.key, "rejected", {"why": "approval record was altered"}, "tampered")
                return self._end(run, "rejected", f"{step.key}: the approval record does not match what was shown")
            return self._done(run, step.key, {"approval_id": appr["id"], "by": appr["decided_by"]})
        if appr["status"] == "rejected":
            return self._end(run, "rejected", f"{step.key}: rejected")
        if self._now() >= appr["expires_at"]:
            self._store.update_approval(appr["id"], status="expired")
            self._event(run, step.key, "expired", {"approval_id": appr["id"]})
            return self._end(run, "rejected", f"{step.key}: the approval expired")
        self._store.update_run(run["id"], status="waiting")
        return False

    # --- bookkeeping --------------------------------------------------------------------------------------------------------------

    def _done(self, run: dict, key: str, output: dict, attempt: int | None = None) -> bool:
        fields = {"status": "succeeded", "output": output, "error": "", "due_at": None}
        if attempt is not None:
            fields["attempt"] = attempt
        self._store.save_step(run["id"], key, **fields)
        self._event(run, key, "step_done", {"output": output})
        return self._bump(run)

    def _bump(self, run: dict) -> bool:
        """The current step is finished: move the place-marker to the next one."""
        current = self._store.get_run(run["id"])
        self._store.update_run(run["id"], cursor=current["cursor"] + 1, status="running")
        return True

    def _end(self, run: dict, status: str, error: str) -> bool:
        """Stop the run and undo what already happened, newest first."""
        wf = self._wf(run["workflow_key"])
        for step in reversed(wf.steps):
            row = self._store.get_step(run["id"], step.key)
            if row is None or row["status"] != "succeeded" or not step.compensate:
                continue
            self._undo(run, step)
        self._store.update_run(run["id"], status=status, error=error[:500])
        self._event(run, None, "run_rejected" if status == "rejected" else "run_failed", {}, error)
        return False

    def _undo(self, run: dict, step: Step) -> None:
        if run["dry_run"]:
            self._event(run, step.key, "would_run", {"undo": step.compensate})
            return
        key = f"{run['id']}:{step.key}:undo"
        try:
            self._handlers[step.compensate](StepContext(run["id"], step.key, key, run["payload"], 1, undo=True))
        except Exception as exc:
            self._event(run, step.key, "compensation_failed", {}, str(exc)[:300])
            return
        self._store.save_step(run["id"], step.key, status="compensated")
        self._event(run, step.key, "compensated", {"undo": step.compensate})

    def _held(self, run: dict) -> bool:
        """The kill switch. A paused workflow stops before its next step and picks up where it was when it is turned back on."""
        paused = self._store.is_paused(run["workflow_key"])
        if paused and run["status"] != "paused":
            self._store.update_run(run["id"], status="paused")
            self._event(run, None, "paused", {})
        if not paused and run["status"] == "paused":
            self._store.update_run(run["id"], status="running")
            self._event(run, None, "resumed", {})
            return False
        return paused

    def _wf(self, key: str) -> Workflow:
        found = self._defs.get(key)
        if found is None:
            raise WorkflowNotFound()
        return found

    def _event(self, run: dict, step: str | None, event: str, result: dict, error: str = "") -> None:
        """One audit row for every transition. A ledger fault is logged and never stops the run."""
        tool = f"workflow:{run['workflow_key']}" + (f":{step}" if step else "")
        try:
            self._audit_sink(
                {
                    "tool": tool,
                    "level": 2,
                    "approval": "card" if event in ("awaiting_approval", "approved", "rejected", "expired") else "not_required",
                    "summary": f"{run['workflow_key']} {step + ' ' if step else ''}{event.replace('_', ' ')}"[:300],
                    "args": {"run_id": run["id"], "step": step or "", "dry_run": run.get("dry_run", False)},
                    "state": _STATE[event],
                    "result": {"event": event, **result},
                    "error": error,
                    "key": hashlib.sha256(
                        f"{run['id']}:{step}:{event}:{self._now().isoformat()}:{json.dumps(result, sort_keys=True, default=str)}".encode()
                    ).hexdigest(),
                }
            )
        except Exception:
            log.exception("workflow audit write failed run=%s event=%s", run["id"], event)
