"""Workflow catalog, graphs, and runs. The tenant comes from the session cookie."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from northcrest_workflows.errors import WorkflowConflict, WorkflowForbidden, WorkflowNotFound, WorkflowRejected
from northcrest_workflows.service import (
    accept_module,
    activate,
    create_workflow,
    deactivate,
    diff_versions,
    guard,
    list_modules,
    list_node_types,
    list_runs,
    list_versions,
    list_workflows,
    read_activity,
    read_diagram,
    read_run,
    read_steps,
    read_workflow,
    remove_workflow,
    rollback_workflow,
    save_step_setting,
    start_demo,
    start_run,
    update_workflow,
)
from northcrest_workflows.step_settings import StepSettingBody
from pydantic import BaseModel, Field

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/workflows", tags=["workflows"])


class NodeBody(BaseModel):
    instance_key: str
    node_key: str
    config: dict = Field(default_factory=dict)
    position_x: float = 0
    position_y: float = 0


class EdgeBody(BaseModel):
    source_key: str
    target_key: str


class WorkflowBody(BaseModel):
    name: str
    nodes: list[NodeBody] = Field(default_factory=list)
    edges: list[EdgeBody] = Field(default_factory=list)
    spec: dict | None = None
    base_version: int | None = None
    tenant_id: str | None = None


class RollbackBody(BaseModel):
    version: int
    base_version: int
    tenant_id: str | None = None


class RunBody(BaseModel):
    idempotency_key: str
    input: dict = Field(default_factory=dict)
    tenant_id: str | None = None


@router.get("/modules", summary="List F2–F23 enablement for the session tenant")
def modules(request: Request) -> dict:
    return _read(request, lambda conn, _user: list_modules(conn))


@router.post("/modules/{module_key}/trigger", summary="Accept a trigger for an enabled module")
def trigger_module(module_key: str, request: Request) -> dict:
    return _read(request, lambda conn, _user: accept_module(conn, module_key))


@router.get("/nodes", summary="List F1–F23 node types")
def nodes(request: Request) -> dict:
    return _read(request, lambda conn, _user: list_node_types(conn))


@router.get("", summary="List tenant workflows")
def index(request: Request, limit: int = 20, cursor: str | None = None) -> dict:
    return _read(request, lambda conn, _user: list_workflows(conn, limit, cursor))


@router.post("", summary="Create a tenant workflow", status_code=201)
def create(body: WorkflowBody, request: Request) -> dict:
    return _manage(
        request,
        body.model_dump(),
        lambda conn, user: create_workflow(conn, body.name, _nodes(body), _edges(body), user.user_id, body.spec),
    )


@router.get("/runs/{run_id}", summary="Get one run and its steps")
def run(run_id: str, request: Request) -> dict:
    checked = _uuid(run_id)
    return _read(request, lambda conn, _user: read_run(conn, checked))


@router.get("/runs/{run_id}/steps", summary="List steps for one run")
def steps(run_id: str, request: Request) -> dict:
    checked = _uuid(run_id)
    return _read(request, lambda conn, _user: read_steps(conn, checked))


@router.get("/{workflow_id}/diagrams/{node_key}", summary="Diagram steps and saved settings")
def diagram(workflow_id: str, node_key: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: read_diagram(conn, checked, node_key))


@router.put("/{workflow_id}/diagrams/{node_key}/steps/{step_id}", summary="Save one step's settings")
def save_step(workflow_id: str, node_key: str, step_id: str, body: StepSettingBody, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(request, body.model_dump(), lambda conn, _user: save_step_setting(conn, checked, node_key, step_id, body))


@router.get("/{workflow_id}", summary="Get a workflow graph")
def show(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: read_workflow(conn, checked))


@router.put("/{workflow_id}", summary="Replace a draft workflow graph")
def replace(workflow_id: str, body: WorkflowBody, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(
        request,
        body.model_dump(),
        lambda conn, user: update_workflow(conn, checked, body.name, _nodes(body), _edges(body), user.user_id, body.spec, body.base_version),
    )


@router.get("/{workflow_id}/versions", summary="List saved spec versions")
def versions(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: list_versions(conn, checked))


@router.get("/{workflow_id}/diff", summary="Diff two saved spec versions")
def diff(workflow_id: str, request: Request, left: int, right: int) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: diff_versions(conn, checked, left, right))


@router.post("/{workflow_id}/rollback", summary="Save an older spec as the next version")
def rollback(workflow_id: str, body: RollbackBody, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(
        request,
        body.model_dump(),
        lambda conn, user: rollback_workflow(conn, checked, body.version, body.base_version, user.user_id),
    )


@router.delete("/{workflow_id}", summary="Soft-delete a workflow")
def delete(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(request, None, lambda conn, _user: remove_workflow(conn, checked))


@router.post("/{workflow_id}/activate", summary="Activate a workflow")
def turn_on(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(request, None, lambda conn, _user: activate(conn, checked))


@router.post("/{workflow_id}/deactivate", summary="Deactivate a workflow")
def turn_off(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(request, None, lambda conn, _user: deactivate(conn, checked))


@router.post("/{workflow_id}/runs", summary="Run a workflow with an idempotency key")
def trigger(workflow_id: str, body: RunBody, request: Request) -> dict:
    checked = _uuid(workflow_id)
    user, dsn = _session(request)
    reject_body_tenant(body.model_dump(), user)
    try:
        guard(user.role, manage=True)
        result = start_run(dsn, user.tenant_id, checked, body.idempotency_key, body.input, user.user_id)
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except WorkflowNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)


@router.get("/{workflow_id}/live", summary="Latest run status for the canvas")
def live(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: read_activity(conn, checked))


@router.post("/{workflow_id}/demo", summary="Start a labeled demo run")
def demo(workflow_id: str, request: Request) -> dict:
    checked = _uuid(workflow_id)
    return _manage(request, None, lambda conn, user: start_demo(conn, checked, user.role, user.user_id))


@router.get("/{workflow_id}/runs", summary="List runs for a workflow")
def runs(workflow_id: str, request: Request, limit: int = 20, cursor: str | None = None) -> dict:
    checked = _uuid(workflow_id)
    return _read(request, lambda conn, _user: list_runs(conn, checked, limit, cursor))


def _nodes(body: WorkflowBody) -> list[dict]:
    return [item.model_dump() for item in body.nodes]


def _edges(body: WorkflowBody) -> list[dict]:
    return [item.model_dump() for item in body.edges]


def _read(request: Request, action) -> dict:
    return _call(request, False, None, action)


def _manage(request: Request, body: dict | None, action) -> dict:
    return _call(request, True, body, action)


def _call(request: Request, manage: bool, body: dict | None, action) -> dict:
    user, dsn = _session(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        guard(user.role, manage=manage)
        with tenant_connection(dsn, user.tenant_id) as conn:
            result = action(conn, user)
    except WorkflowConflict as exc:
        raise HTTPException(status_code=409, detail={"message": str(exc), "version": exc.version}) from exc
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except WorkflowNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    return current_user(request), settings().database_url


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
