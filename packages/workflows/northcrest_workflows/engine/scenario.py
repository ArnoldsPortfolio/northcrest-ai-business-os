"""Scenario tests for workflows. A scenario is a JSON file: a workflow, fake handlers, a list of events, and what must be true at the end.

Every later workflow is tested by writing one of these files. Nothing outside the engine's own ports is touched, so a scenario runs in
milliseconds and sends nothing real. See tests/scenarios/ for examples.

    {"name": "...", "workflow": {...}, "handlers": {"text": {"sends": {"channel": "text", "body": "Hi"}}},
     "events": [{"do": "start", "trigger": "t1", "payload": {}}, {"do": "advance_time", "seconds": 3600}, {"do": "approve", "step": "ok", "role": "owner"}],
     "expect": {"steps": ["a", "b"], "approvals": [{"step": "ok", "status": "approved"}], "messages": [{"channel": "text"}], "run_status": "succeeded"}}

Events: start, advance_time, approve, reject, complete_task, edit_payload, pause, unpause, restart (a new Engine over the same store), tick.
Handler options: sends (a message recorded on success), fails (raise this many times first), crash_once (the process "dies" once, after the work).
Expect keys (all optional): steps (finished steps, in order), approvals, messages, tasks, run_status, events_include, events_exclude, last_error_contains.
"""

import copy
from datetime import datetime, timedelta

from northcrest_workflows.engine.definition import Retry, Step, Workflow
from northcrest_workflows.engine.memory import MemoryAudit, MemoryStore, MemoryTasks
from northcrest_workflows.engine.runner import Engine
from northcrest_workflows.errors import WorkflowError


class _Clock:
    def __init__(self, start: str) -> None:
        self.at = datetime.fromisoformat(start.replace("Z", "+00:00"))

    def __call__(self) -> datetime:
        return self.at


def workflow_from(doc: dict) -> Workflow:
    steps = []
    for item in doc["steps"]:
        item = dict(item)
        item["retry"] = Retry(**item.pop("retry", {}))
        item["escalate_to"] = tuple(item.pop("escalate_to", ()))
        if "approvers" in item:
            item["approvers"] = tuple(item["approvers"])
        steps.append(Step(**item))
    return Workflow(doc["key"], doc.get("trigger", ""), tuple(steps))


class Scenario:
    def __init__(self, spec: dict) -> None:
        self.spec = spec
        self.store, self.tasks, self.audit = MemoryStore(), MemoryTasks(), MemoryAudit()
        self.clock = _Clock(spec.get("start_time", "2026-12-30T12:00:00Z"))
        self.messages: list[dict] = []
        self.errors: list[str] = []
        self._fails = {name: int(opt.get("fails", 0)) for name, opt in spec.get("handlers", {}).items()}
        self._crash = {name for name, opt in spec.get("handlers", {}).items() if opt.get("crash_once")}
        self.world = None
        if spec.get("library"):
            self.workflow, self._library_handlers, self._context, self.world = _library(spec["library"], spec.get("ports", {}), self.clock)
        else:
            self.workflow, self._library_handlers, self._context = workflow_from(spec["workflow"]), {}, None
        self.engine = self._build()

    def _build(self) -> Engine:
        bundle = self.spec.get("context")
        context = self._context or ((lambda run: copy.deepcopy(bundle)) if bundle else None)
        engine = Engine(self.store, self._handlers(), self.tasks, self.audit, None, self.clock, context)
        engine.register(self.workflow)
        return engine

    def _handlers(self) -> dict:
        if self._library_handlers:
            return self._library_handlers
        names = set(self.spec.get("handlers", {})) | {s.action for s in self.workflow.steps} | {s.compensate for s in self.workflow.steps if s.compensate}
        return {name: self._handler(name, self.spec.get("handlers", {}).get(name, {})) for name in names if name}

    def _handler(self, name: str, option: dict):
        def run(ctx):
            if self._fails.get(name, 0) > 0:
                self._fails[name] -= 1
                raise RuntimeError(f"{name} failed on purpose")
            if option.get("sends"):
                self.messages.append({**option["sends"], "step": ctx.step_key, "undo": ctx.undo})
            if name in self._crash:
                self._crash.discard(name)
                raise SystemExit("process died")
            return {}

        return run

    def play(self) -> "Scenario":
        for event in self.spec["events"]:
            try:
                self._do(event)
            except SystemExit:
                self.errors.append("crashed")
            except WorkflowError as exc:
                self.errors.append(str(exc))
        return self

    def _run_id(self) -> str:
        return next(iter(self.store.runs))

    def _approval(self, step: str) -> dict:
        return next(a for a in reversed(list(self.store.approvals.values())) if a["step_key"] == step and a["status"] == "pending")

    def _do(self, event: dict) -> None:
        action = getattr(self, f"_on_{event['do']}", None)
        if action is None:
            raise ValueError(f"Unknown scenario event: {event['do']}")
        action(event)

    def _on_start(self, event: dict) -> None:
        self.engine.start(self.workflow.key, event["trigger"], event.get("payload", {}), bool(event.get("dry_run")))

    def _on_advance_time(self, event: dict) -> None:
        self.clock.at += timedelta(seconds=float(event["seconds"]))
        self.engine.resume_all()

    def _answer(self, event: dict, approved: bool) -> None:
        appr = self._approval(event["step"])
        self.engine.decide(appr["id"], approved, event.get("user", "u1"), event.get("role", "owner"), event.get("seen_hash", ""))

    def _on_approve(self, event: dict) -> None:
        self._answer(event, True)

    def _on_reject(self, event: dict) -> None:
        self._answer(event, False)

    def _on_complete_task(self, event: dict) -> None:
        self.engine.complete_task(self._run_id(), event["step"], event.get("user", "u1"))

    def _on_edit_payload(self, event: dict) -> None:
        run_id = self._run_id()
        self.engine.edit_payload(run_id, {**self.store.get_run(run_id)["payload"], **event["payload"]})  # a person changes some fields, not all

    def _on_world(self, event: dict) -> None:
        """A person acts on the fake world outside the engine (assigns a job on the board, checks in)."""
        getattr(self.world, event["call"])(*event.get("args", []))

    def _on_pause(self, event: dict) -> None:
        self.engine.pause(self.workflow.key)

    def _on_unpause(self, event: dict) -> None:
        self.engine.unpause(self.workflow.key)

    def _on_restart(self, event: dict) -> None:
        self.engine = self._build()
        self.engine.resume_all()

    def _on_tick(self, event: dict) -> None:
        self.engine.resume_all()

    def observed(self) -> dict:
        rows = self.audit.rows
        run = self.store.runs[self._run_id()] if self.store.runs else {}
        return {
            "steps": [r["args"]["step"] for r in rows if r["result"]["event"] == "step_done" and not r["args"]["dry_run"]],
            "approvals": [{"step": a["step_key"], "status": a["status"]} for a in self.store.approvals.values()],
            "messages": self.messages,
            "tasks": [
                {"step": t["step_key"], "role": t["role"], "history": t["history"], "level": t["level"], "context": t["context"]} for t in self.tasks.created
            ],
            "run_status": run.get("status", ""),
            "events": self.audit.events(),
            "errors": self.errors,
            "world": self.world.observe() if self.world else {},
        }


def check(spec: dict) -> list[str]:
    """Play a scenario and return what did not match. An empty list means it passed."""
    seen = Scenario(spec).play().observed()
    want = spec.get("expect", {})
    bad = [f"{key}: expected {want[key]!r}, saw {seen[key]!r}" for key in ("steps", "approvals", "run_status") if key in want and seen[key] != want[key]]
    for key in ("messages", "tasks"):
        if key in want and not _subset(want[key], seen[key]):
            bad.append(f"{key}: expected {want[key]!r}, saw {[{k: v for k, v in item.items() if k != 'context'} for item in seen[key]]!r}")
    bad += [f"event {name!r} never happened; saw {seen['events']!r}" for name in want.get("events_include", []) if name not in seen["events"]]
    bad += [f"event {name!r} happened but should not have" for name in want.get("events_exclude", []) if name in seen["events"]]
    bad += [
        f"no error containing {text!r}; saw {seen['errors']!r}" for text in want.get("errors_contain", []) if not any(text in err for err in seen["errors"])
    ]
    bad += _world(want, seen["world"])
    return bad


_CORE = {"steps", "approvals", "run_status", "messages", "tasks", "events_include", "events_exclude", "errors_contain"}


def _world(want: dict, world: dict) -> list[str]:
    """Anything else in `expect` is checked against what the workflow's fake outside world saw (texts, pages, flags, and so on)."""
    bad = []
    for key, value in want.items():
        if key not in _CORE:
            bad += _one(key, value, world)
    return bad


def _one(key: str, value, world: dict) -> list[str]:
    if key.endswith("_has"):
        return _has(key[:-4], value, world.get(key[:-4]))
    if key.endswith("_include"):
        return [f"{key[:-8]}: {item!r} missing from {world.get(key[:-8])!r}" for item in value if item not in world.get(key[:-8], [])]
    if key.endswith("_exclude"):
        return [f"{key[:-8]}: {item!r} should not be in {world.get(key[:-8])!r}" for item in value if item in world.get(key[:-8], [])]
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return [] if _subset(value, world.get(key, [])) else [f"{key}: expected {value!r}, saw {world.get(key)!r}"]
    return [] if world.get(key) == value else [f"{key}: expected {value!r}, saw {world.get(key)!r}"]


def _within(want, seen) -> bool:
    """True when `want` is contained in `seen`: dicts match key by key (extra keys are fine), anything else must be equal."""
    if isinstance(want, dict) and isinstance(seen, dict):
        return all(k in seen and _within(v, seen[k]) or (v is None and k not in seen) for k, v in want.items())
    return want == seen


def _has(name: str, want, seen) -> list[str]:
    """`<name>_has`: a dict whose listed entries must match, or a list whose every listed item must match some seen item. Extra things seen are fine."""
    if isinstance(want, dict):
        return [f"{name}: expected {k}={v!r}, saw {(seen or {}).get(k)!r}" for k, v in want.items() if not _within(v, (seen or {}).get(k))]
    return [f"{name}: nothing matches {item!r}" for item in want if not any(all(row.get(k) == v for k, v in item.items()) for row in seen or [])]


def _library(name: str, ports: dict, clock):
    """A domain workflow's real handlers wired to fake ports. Add new workflows here as they are built."""
    if name == "lead_response":
        from northcrest_workflows.lead_response.fakes import build

        return build(ports, clock)
    if name == "recurring_revenue_and_reputation":
        from northcrest_workflows.recurring_revenue_and_reputation.fakes import build as build_recurring

        return build_recurring(ports, clock)
    if name == "invoice_to_cash":
        from northcrest_workflows.invoice_to_cash.fakes import build as build_invoice

        return build_invoice(ports, clock)
    if name == "estimate_and_pricing":
        from northcrest_workflows.estimate_and_pricing.fakes import build as build_estimate

        return build_estimate(ports, clock)
    if name == "job_execution":
        from northcrest_workflows.job_execution.fakes import build as build_job

        return build_job(ports, clock)
    if name == "dispatch_and_schedule":
        from northcrest_workflows.dispatch_and_schedule.fakes import build as build_dispatch

        return build_dispatch(ports, clock)
    if name == "book_and_triage":
        from northcrest_workflows.book_and_triage.fakes import build as build_booking

        return build_booking(ports, clock)
    raise ValueError(f"Unknown workflow library: {name}")


def _subset(expected: list[dict], seen: list[dict]) -> bool:
    """Same length, and each expected item's fields match the item seen in the same position."""
    return len(expected) == len(seen) and all(all(item.get(k) == v for k, v in want.items()) for want, item in zip(expected, seen, strict=True))
