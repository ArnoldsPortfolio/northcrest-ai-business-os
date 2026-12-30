"""The reusable workflow engine: retries, resume after a crash, duplicate triggers, approval expiry and tampering, the kill switch, dry-run."""

from datetime import datetime, timedelta, timezone

import pytest
from northcrest_workflows.engine import Engine, Retry, Step, Workflow
from northcrest_workflows.engine.memory import MemoryAudit, MemoryStore, MemoryTasks
from northcrest_workflows.errors import WorkflowForbidden, WorkflowRejected


class Clock:
    def __init__(self) -> None:
        self.at = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.at

    def move(self, **kw) -> None:
        self.at += timedelta(**kw)


class Rig:
    """One store shared by every Engine built from it, so building a new Engine is a restart."""

    def __init__(self, *steps: Step, policy=None) -> None:
        self.store, self.tasks, self.audit, self.clock = MemoryStore(), MemoryTasks(), MemoryAudit(), Clock()
        self.calls: list[str] = []
        self.flaky = 0
        self.crash_after: str | None = None
        self.workflow = Workflow("demo", "lead.created", tuple(steps))
        self.policy = policy
        self.engine = self.build()

    def build(self) -> Engine:
        engine = Engine(self.store, self._handlers(), self.tasks, self.audit, self.policy, self.clock)
        engine.register(self.workflow)
        return engine

    def _handlers(self) -> dict:
        def say(name):
            def run(ctx):
                self.calls.append(f"{name}#{ctx.attempt}")
                if name == "boom":
                    raise RuntimeError("always fails")
                if name == "flaky" and self.flaky > 0:
                    self.flaky -= 1
                    raise RuntimeError("provider down")
                if self.crash_after == name:
                    self.crash_after = None
                    raise SystemExit("process died")  # not an Exception: nothing after the handler runs
                return {"name": name}

            return run

        return {name: say(name) for name in ("first", "flaky", "last", "undo_first", "boom")}


def auto(key: str, action: str | None = None, **kw) -> Step:
    return Step(key, "auto", action or key, **kw)


def test_steps_run_in_order_and_each_transition_is_audited():
    rig = Rig(auto("first"), auto("last"))
    run = rig.engine.start("demo", "t1", {"lead": 1})
    assert run["status"] == "succeeded" and rig.calls == ["first#1", "last#1"]
    events = rig.audit.events()
    assert events[0] == "created" and events[-1] == "run_done" and events.count("step_done") == 2
    assert all(row["tool"].startswith("workflow:demo") for row in rig.audit.rows)


def test_a_failing_step_retries_then_succeeds():
    rig = Rig(auto("flaky", retry=Retry(max_attempts=3)), auto("last"))
    rig.flaky = 2
    run = rig.engine.start("demo", "t1", {})
    assert run["status"] == "succeeded" and rig.calls[:3] == ["flaky#1", "flaky#2", "flaky#3"]
    assert rig.audit.events().count("retry_scheduled") == 2


def test_retries_that_run_out_fail_the_run_and_undo_earlier_steps_newest_first():
    rig = Rig(auto("first", compensate="undo_first"), auto("boom", retry=Retry(max_attempts=2)))
    run = rig.engine.start("demo", "t1", {})
    assert run["status"] == "failed" and "boom" in run["error"]
    assert rig.calls == ["first#1", "boom#1", "boom#2", "undo_first#1"]
    assert "compensated" in rig.audit.events() and rig.store.get_step(run["id"], "first")["status"] == "compensated"


def test_backoff_waits_on_the_clock_and_resumes_when_due():
    rig = Rig(auto("flaky", retry=Retry(max_attempts=3, backoff_seconds=60)))
    rig.flaky = 1
    run = rig.engine.start("demo", "t1", {})
    assert run["status"] == "waiting" and rig.calls == ["flaky#1"]
    assert rig.engine.advance(run["id"])["status"] == "waiting" and rig.calls == ["flaky#1"]
    rig.clock.move(seconds=61)
    assert rig.engine.advance(run["id"])["status"] == "succeeded" and rig.calls == ["flaky#1", "flaky#2"]


def test_crash_mid_run_resumes_without_repeating_finished_steps():
    rig = Rig(auto("first"), auto("last"))
    rig.crash_after = "last"
    with pytest.raises(SystemExit):
        rig.engine.start("demo", "t1", {})
    assert rig.calls == ["first#1", "last#1"]
    restarted = rig.build()  # a new process over the same database
    assert restarted.resume_all() == 1
    run = next(iter(rig.store.runs.values()))
    assert run["status"] == "succeeded"
    assert rig.calls == ["first#1", "last#1", "last#1"]  # "first" was not repeated; "last" is retried with the same key


def test_the_same_trigger_twice_is_one_run():
    rig = Rig(auto("first"))
    one = rig.engine.start("demo", "lead-9", {})
    two = rig.engine.start("demo", "lead-9", {})
    assert one["id"] == two["id"] and rig.calls == ["first#1"] and len(rig.store.runs) == 1
    assert "duplicate_trigger" in rig.audit.events()


def gate(**kw) -> Step:
    return Step("ok", "approval_gate", "send_quote", **kw)


def test_a_gate_waits_for_a_person_then_continues_on_yes():
    rig = Rig(gate(), auto("last"))
    run = rig.engine.start("demo", "t1", {"total": 900})
    assert run["status"] == "waiting" and rig.calls == []
    appr = next(iter(rig.store.approvals.values()))
    with pytest.raises(WorkflowForbidden):
        rig.engine.decide(appr["id"], True, "u2", "technician")
    done = rig.engine.decide(appr["id"], True, "u1", "owner", seen_hash=appr["payload_hash"])
    assert done["status"] == "succeeded" and rig.calls == ["last#1"]


def test_an_expired_gate_is_a_rejection_never_an_approval():
    rig = Rig(auto("first", compensate="undo_first"), gate(timeout_seconds=3600), auto("last"))
    run = rig.engine.start("demo", "t1", {})
    rig.clock.move(hours=2)
    final = rig.engine.advance(run["id"])
    assert final["status"] == "rejected" and "expired" in final["error"]
    assert "last#1" not in rig.calls and "expired" in rig.audit.events()
    appr = next(iter(rig.store.approvals.values()))
    assert appr["status"] == "expired"
    with pytest.raises(WorkflowRejected):
        rig.engine.decide(appr["id"], True, "u1", "owner")
    assert rig.store.get_step(run["id"], "first")["status"] == "compensated"


def test_an_edited_payload_voids_the_old_approval_and_asks_again():
    rig = Rig(gate(), auto("last"))
    run = rig.engine.start("demo", "t1", {"total": 900})
    first = next(iter(rig.store.approvals.values()))
    rig.engine.edit_payload(run["id"], {"total": 9000})
    approvals = list(rig.store.approvals.values())
    assert [a["status"] for a in approvals] == ["superseded", "pending"] and approvals[1]["payload_hash"] != first["payload_hash"]
    with pytest.raises(WorkflowRejected):  # someone answering the old card they were shown
        rig.engine.decide(first["id"], True, "u1", "owner", seen_hash=first["payload_hash"])
    final = rig.engine.decide(approvals[1]["id"], True, "u1", "owner")
    assert final["status"] == "succeeded"


def test_an_approval_given_then_edited_before_it_is_used_is_not_honored():
    rig = Rig(auto("first"), gate(), auto("last"))
    rig.engine.pause("demo")
    run = rig.engine.start("demo", "t1", {"total": 900})
    rig.engine.unpause("demo")
    appr = next(iter(rig.store.approvals.values()))
    rig.store.update_approval(appr["id"], status="approved")
    rig.store.runs[run["id"]]["payload"] = {"total": 1}  # changed behind the engine's back
    rig.engine.advance(run["id"])
    assert rig.store.approvals[appr["id"]]["status"] == "superseded" and rig.calls[-1] != "last#1"


def test_a_tampered_approval_record_is_refused():
    rig = Rig(gate(), auto("last"))
    run = rig.engine.start("demo", "t1", {"total": 900})
    appr = next(iter(rig.store.approvals.values()))
    rig.store.approvals[appr["id"]]["status"] = "approved"
    rig.store.approvals[appr["id"]]["payload"] = {"total": 1}  # the saved text no longer matches its hash
    final = rig.engine.advance(run["id"])
    assert final["status"] == "rejected" and rig.calls == []


def test_a_policy_denial_rejects_at_once_and_a_gate_never_auto_approves():
    rig = Rig(gate(), auto("last"), policy=lambda step, run: "deny")
    assert rig.engine.start("demo", "t1", {})["status"] == "rejected" and rig.store.approvals == {}


def test_pause_mid_run_stops_before_the_next_step_and_resumes_after():
    rig = Rig(auto("first"), Step("nap", "wait", timeout_seconds=60), auto("last"))
    run = rig.engine.start("demo", "t1", {})
    assert run["status"] == "waiting" and rig.calls == ["first#1"]
    rig.engine.pause("demo")
    rig.clock.move(seconds=120)
    assert rig.engine.advance(run["id"])["status"] == "paused" and rig.calls == ["first#1"]
    assert rig.engine.start("demo", "t2", {})["status"] == "paused"  # new triggers are held, not lost
    rig.engine.unpause("demo")
    assert rig.store.get_run(run["id"])["status"] == "succeeded" and rig.calls == ["first#1", "last#1", "first#1"]
    assert "paused" in rig.audit.events() and "resumed" in rig.audit.events()


def test_dry_run_logs_what_would_happen_and_calls_nothing():
    rig = Rig(auto("first", compensate="undo_first"), gate(), Step("t", "human_only", role="dispatcher"), auto("last"))
    run = rig.engine.start("demo", "t1", {}, dry_run=True)
    assert run["status"] == "succeeded" and rig.calls == [] and rig.tasks.created == [] and rig.store.approvals == {}
    assert rig.audit.events().count("would_run") == 4


def test_a_human_only_step_makes_one_task_for_the_role_and_waits_for_a_person():
    rig = Rig(Step("call", "human_only", role="dispatcher", timeout_seconds=1800, title="Call the customer"), auto("last"))
    run = rig.engine.start("demo", "t1", {})
    rig.engine.advance(run["id"])
    rig.build().resume_all()
    assert len(rig.tasks.created) == 1 and rig.tasks.created[0]["role"] == "dispatcher"
    assert rig.tasks.created[0]["due_at"] == rig.clock.at + timedelta(seconds=1800)
    assert rig.engine.complete_task(run["id"], "call", "u1")["status"] == "succeeded" and rig.calls == ["last#1"]


def test_step_definitions_are_checked():
    with pytest.raises(ValueError):
        Step("x", "magic", "a")
    with pytest.raises(ValueError):
        Step("x", "human_only")
    with pytest.raises(ValueError):
        Workflow("w", "t", (auto("a"), auto("a")))


# --- the same engine on Postgres: runs survive a restart, and every transition lands in the action ledger -----------------------------


def test_postgres_runs_survive_a_restart_and_write_the_ledger():
    import os

    import psycopg
    from northcrest_adapters.action_log import PostgresActionLog
    from northcrest_db.session import tenant_connection
    from northcrest_workflows.engine.pg_store import PostgresEngineStore, PostgresEngineTasks

    migrate, app = os.environ["DATABASE_URL_MIGRATE"], os.environ["DATABASE_URL"]
    with psycopg.connect(migrate) as admin:
        tenant = str(admin.execute("SELECT id FROM tenants ORDER BY created_at LIMIT 1").fetchone()[0])
        for table in ("engine_approvals", "engine_steps"):
            admin.execute(f"DELETE FROM {table} WHERE run_id IN (SELECT id FROM engine_runs WHERE workflow_key LIKE 'pg_%')")
        admin.execute("DELETE FROM tasks WHERE run_id IN (SELECT id FROM engine_runs WHERE workflow_key LIKE 'pg_%')")
        admin.execute("DELETE FROM engine_runs WHERE workflow_key LIKE 'pg_%'")
        admin.commit()
    workflow = Workflow(
        "pg_demo", "t", (Step("ok", "approval_gate", "send_quote"), Step("call", "human_only", "", role="dispatcher", timeout_seconds=900), auto("last"))
    )
    calls: list[str] = []

    def build(conn):
        engine = Engine(
            PostgresEngineStore(conn), {"last": lambda ctx: calls.append(ctx.idem_key) or {}}, PostgresEngineTasks(conn), PostgresActionLog(conn).record
        )
        engine.register(workflow)
        return engine

    with tenant_connection(app, tenant) as conn:
        run = build(conn).start("pg_demo", "trigger-1", {"total": 900})
        assert build(conn).start("pg_demo", "trigger-1", {"total": 900})["id"] == run["id"]
    with tenant_connection(app, tenant) as conn:  # a new connection and a new Engine: a restart
        engine = build(conn)
        approval = conn.execute("SELECT id, payload_hash FROM engine_approvals WHERE run_id = %(r)s", {"r": run["id"]}).fetchone()
        assert engine.decide(str(approval["id"]), True, "u1", "owner", approval["payload_hash"])["status"] == "waiting"
        task = conn.execute("SELECT assigned_role, sla_due_at, run_id FROM tasks WHERE run_id = %(r)s", {"r": run["id"]}).fetchall()
        assert len(task) == 1 and task[0]["assigned_role"] == "dispatcher" and task[0]["sla_due_at"] is not None
    with tenant_connection(app, tenant) as conn:
        assert build(conn).complete_task(run["id"], "call", "u2")["status"] == "succeeded"
        assert calls == [f"{run['id']}:last"]
        events = [
            row["result"]["event"] for row in conn.execute("SELECT result FROM action_log WHERE tool LIKE 'workflow:pg_demo%' ORDER BY created_at").fetchall()
        ]
        assert {"created", "awaiting_approval", "approved", "task_created", "run_done", "duplicate_trigger"} <= set(events)
    with psycopg.connect(migrate) as admin:
        admin.execute("DELETE FROM tasks WHERE run_id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM engine_approvals WHERE run_id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM engine_steps WHERE run_id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM engine_runs WHERE id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM action_log WHERE tool LIKE 'workflow:pg_%'")  # other tests count ledger rows
        admin.commit()


def test_postgres_escalation_moves_the_task_up_a_role_with_the_customer_bundle():
    import os

    import psycopg
    from northcrest_adapters.action_log import PostgresActionLog
    from northcrest_db.session import tenant_connection
    from northcrest_workflows.engine.context import PostgresContextSource
    from northcrest_workflows.engine.pg_store import PostgresEngineStore, PostgresEngineTasks

    migrate, app = os.environ["DATABASE_URL_MIGRATE"], os.environ["DATABASE_URL"]
    with psycopg.connect(migrate) as admin:
        tenant, contact, name = (str(v) for v in admin.execute("SELECT tenant_id, id, full_name FROM contacts WHERE deleted_at IS NULL LIMIT 1").fetchone())
    workflow = Workflow("pg_ladder", "t", (Step("call", "human_only", "", role="dispatcher", escalate_to=("admin", "owner"), timeout_seconds=600),))
    clock = Clock()

    def build(conn):
        engine = Engine(PostgresEngineStore(conn), {}, PostgresEngineTasks(conn), PostgresActionLog(conn).record, None, clock, PostgresContextSource(conn))
        engine.register(workflow)
        return engine

    with tenant_connection(app, tenant) as conn:
        run = build(conn).start("pg_ladder", "esc-1", {"contact_id": contact})
    for _ in range(3):
        clock.move(seconds=601)
        with tenant_connection(app, tenant) as conn:
            build(conn).resume_all()
    with tenant_connection(app, tenant) as conn:
        task = conn.execute("SELECT assigned_role, escalation_level, context FROM tasks WHERE run_id = %(r)s", {"r": run["id"]}).fetchone()
        events = [r["result"]["event"] for r in conn.execute("SELECT result FROM action_log WHERE tool LIKE 'workflow:pg_ladder%'").fetchall()]
    assert task["assigned_role"] == "owner" and task["escalation_level"] == 2
    assert task["context"]["customer"]["name"] == name and {"history", "transcript", "agent_activity"} <= set(task["context"])
    assert events.count("escalated") == 2 and "escalation_exhausted" in events
    with psycopg.connect(migrate) as admin:
        admin.execute("DELETE FROM tasks WHERE run_id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM engine_steps WHERE run_id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM engine_runs WHERE id = %(r)s", {"r": run["id"]})
        admin.execute("DELETE FROM action_log WHERE tool LIKE 'workflow:pg_%'")  # other tests count ledger rows
        admin.commit()
