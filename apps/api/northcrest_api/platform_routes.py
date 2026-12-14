"""Platform-admin routes. Tenant staff cannot call these."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_workflows.errors import WorkflowForbidden, WorkflowNotFound, WorkflowRejected
from northcrest_workflows.service import grant_module, platform_admin
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/platform", tags=["platform"])


class ModuleBody(BaseModel):
    enabled: bool


@router.put("/workflow-modules/{tenant_id}/{module_key}", summary="Enable or disable one module for a tenant")
def set_module(tenant_id: str, module_key: str, body: ModuleBody, request: Request) -> dict:
    user, settings = _session(request)
    target = _uuid(tenant_id)
    try:
        platform_admin(user.role)
        result = grant_module(settings.platform_url, target, module_key, body.enabled)
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except WorkflowNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    return current_user(request), settings()


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
