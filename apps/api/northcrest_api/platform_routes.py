"""Platform-admin routes. Tenant staff cannot call these."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.quota_store import QuotaRejected, TenantQuotaStore
from northcrest_workflows.errors import WorkflowForbidden, WorkflowNotFound, WorkflowRejected
from northcrest_workflows.service import grant_module, platform_admin
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/platform", tags=["platform"])


class ModuleBody(BaseModel):
    enabled: bool


class QuotaBody(BaseModel):
    daily_token_limit: int | None = None
    monthly_token_limit: int | None = None
    monthly_email_limit: int | None = None
    monthly_sms_limit: int | None = None
    monthly_voice_minute_limit: int | None = None
    plan_tier: str | None = None
    feature_overrides: dict | None = None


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


@router.get("/quotas")
def list_quotas(request: Request) -> dict:
    store = _quota_store(request)
    return jsonable({"companies": store.listing()})


@router.put("/quotas/{tenant_id}")
def save_quota(tenant_id: str, body: QuotaBody, request: Request) -> dict:
    store = _quota_store(request)
    try:
        return jsonable(store.save(_uuid(tenant_id), body.model_dump()))
    except LookupError:
        raise HTTPException(status_code=404, detail="Not found") from None
    except QuotaRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _quota_store(request: Request) -> TenantQuotaStore:
    user, settings = _session(request)
    try:
        platform_admin(user.role)
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail="Only the platform admin can change company quotas") from exc
    return TenantQuotaStore(settings.platform_url)


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    return current_user(request), settings()


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
