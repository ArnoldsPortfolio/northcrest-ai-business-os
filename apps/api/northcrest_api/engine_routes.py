"""Runs, approvals and tasks of the domain workflows (W1 to W8) that are live on Postgres. The tenant and the role come from the session cookie.

The engine itself decides who may answer an approval; these routes only pass the signed-in person's role through. Nothing here lets a body choose a tenant.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from northcrest_workflows.engine.live import LIVE, Live
from northcrest_workflows.errors import WorkflowConflict, WorkflowForbidden, WorkflowNotFound, WorkflowRejected
from pydantic import BaseModel, Field

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/engine", tags=["engine"])
OFFICE = ("owner", "admin", "dispatcher")
FIELD = (*OFFICE, "technician")


class DecideBody(BaseModel):
    approved: bool
    seen_hash: str = ""
    tenant_id: str | None = None


class LeadBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    payload: dict = Field(default_factory=dict)
    dry_run: bool = False
    tenant_id: str | None = None


@router.get("/runs", summary="Recent runs of the live workflows")
def runs(request: Request, workflow: str | None = None, status: str | None = None, limit: int = 30) -> dict:
    def read(conn, _user, _live):
        rows = conn.execute(
            """
            SELECT id, workflow_key, status, payload, dry_run, error, created_at, updated_at FROM engine_runs
            WHERE workflow_key = ANY(%(live)s) AND (%(wf)s::text IS NULL OR workflow_key = %(wf)s) AND (%(st)s::text IS NULL OR status = %(st)s)
            ORDER BY created_at DESC LIMIT %(n)s
            """,
            {"live": list(LIVE), "wf": workflow, "st": status, "n": min(max(limit, 1), 100)},
        ).fetchall()
        return {"items": [_run(r) for r in rows]}

    return _do(request, read)


@router.get("/approvals", summary="Approvals waiting on a person, with whether the signed-in role may answer")
def approvals(request: Request) -> dict:
    def read(conn, user, _live):
        rows = conn.execute(
            """
            SELECT a.id, a.run_id, a.step_key, a.payload_hash, a.expires_at, a.approvers, r.workflow_key, r.payload
            FROM engine_approvals a JOIN engine_runs r ON r.id = a.run_id
            WHERE a.status = 'pending' ORDER BY a.expires_at LIMIT 100
            """
        ).fetchall()
        return {"items": [{**_ids(r), "can_answer": user.role in r["approvers"], "approvers": list(r["approvers"])} for r in rows]}

    return _do(request, read)


@router.post("/approvals/{approval_id}/decide", summary="Approve or reject; the engine checks the role")
def decide(approval_id: str, body: DecideBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.decide(approval_id, body.approved, user.user_id, user.role, body.seen_hash)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


@router.get("/tasks", summary="Open tasks the workflows handed to people")
def tasks(request: Request) -> dict:
    def read(conn, user, _live):
        rows = conn.execute(
            """
            SELECT id, title, assigned_role, sla_due_at, escalation_level, run_id, step_key, context FROM tasks
            WHERE run_id IS NOT NULL AND status = 'open' AND deleted_at IS NULL AND (%(role)s <> 'technician' OR assigned_role = 'technician')
            ORDER BY sla_due_at NULLS LAST LIMIT 100
            """,
            {"role": user.role},
        ).fetchall()
        return {"items": [_ids(r) for r in rows]}

    return _do(request, read, roles=FIELD)


@router.post("/runs/{run_id}/tasks/{step_key}/complete", summary="A person finished the work a workflow handed them")
def complete(run_id: str, step_key: str, request: Request) -> dict:
    def act(conn, user, live):
        if user.role == "technician":  # a technician finishes only the tasks handed to technicians
            mine = conn.execute(
                "SELECT 1 FROM tasks WHERE run_id = %(r)s AND step_key = %(s)s AND assigned_role = 'technician'", {"r": run_id, "s": step_key}
            ).fetchone()
            if mine is None:
                raise WorkflowForbidden("That task is not assigned to technicians")
        run = live.engine.complete_task(run_id, step_key, user.user_id)
        conn.execute("UPDATE tasks SET status = 'done' WHERE run_id = %(r)s AND step_key = %(s)s", {"r": run_id, "s": step_key})
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, roles=FIELD)


@router.post("/booking/runs", summary="Start book_and_triage for a request (the same key returns the same run)", status_code=201)
def start_booking(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.start("book_and_triage", body.idempotency_key, body.payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


@router.post("/dispatch/runs", summary="Start dispatch_and_schedule (dispatch, call_out, overrun, and so on; one key, one run)", status_code=201)
def start_dispatch(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.start("dispatch_and_schedule", body.idempotency_key, body.payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


@router.post("/jobs/runs", summary="Start job_execution (execute, hazard, declined, callback, and so on; one key, one run)", status_code=201)
def start_job(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.start("job_execution", body.idempotency_key, body.payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump(), roles=FIELD)


@router.post("/jobs/actions/{kind}", summary="One technician app action (photo, checklist, note, part, signature, check in or out); a replayed id does nothing")
def job_action(kind: str, request: Request, body: dict) -> dict:
    def act(conn, user, live):
        try:
            return live.desk.apply_action(kind, body)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _do(request, act, body, roles=FIELD)


@router.post("/estimates/runs", summary="Start estimate_and_pricing (build, reply, discount, revise, cancel, and so on; one key, one run)", status_code=201)
def start_estimate(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.start("estimate_and_pricing", body.idempotency_key, body.payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


@router.post("/invoices/runs", summary="Start invoice_to_cash (draft, payment, refund, dispute, and so on; one key, one run)", status_code=201)
def start_invoice(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        run = live.engine.start("invoice_to_cash", body.idempotency_key, body.payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


@router.post("/sweep", summary="Resume waiting runs and send the reminders that are due (the worker will do this on a timer)")
def sweep(request: Request) -> dict:
    return _do(request, lambda conn, user, live: live.sweep())


@router.post("/lead-response/runs", summary="Start lead_response for a lead (the same key returns the same run)", status_code=201)
def start_lead_response(body: LeadBody, request: Request) -> dict:
    def act(conn, user, live):
        payload = {"received_at": datetime.now(UTC).isoformat(), **body.payload}  # when it reached us, unless the sender says otherwise
        run = live.engine.start("lead_response", body.idempotency_key, payload, body.dry_run)
        return {"run_id": run["id"], "status": run["status"]}

    return _do(request, act, body.model_dump())


def _do(request: Request, action, body: dict | None = None, roles: tuple[str, ...] = OFFICE) -> dict:
    from northcrest_api.intake_routes import sms_provider
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role not in roles:
        raise HTTPException(status_code=403, detail="Not allowed for your role")
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            from northcrest_db.intake_store import IntakeStore

            from northcrest_api.intake_routes import _notifier

            number = str((IntakeStore(conn).texting_settings() or {}).get("from_number") or "")
            live = Live(conn, sms_provider(), _notifier(conn), number)
            return jsonable(action(conn, user, live))
    except WorkflowConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except WorkflowNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _ids(row: dict) -> dict:
    return {k: (str(v) if k.endswith("id") or k == "id" else v) for k, v in dict(row).items()}


def _run(row: dict) -> dict:
    return {**_ids(row), "customer": (row["payload"] or {}).get("name", ""), "channel": (row["payload"] or {}).get("channel", "")}
