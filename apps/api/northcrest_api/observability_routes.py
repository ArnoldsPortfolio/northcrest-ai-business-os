"""Platform-admin observability. Tenant staff receive 403, same as quotas."""

from fastapi import APIRouter, HTTPException, Query, Request
from northcrest_observability.snapshot import ObservabilitySnapshot
from northcrest_workflows.errors import WorkflowForbidden
from northcrest_workflows.service import platform_admin

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/observability")
def observability(
    request: Request,
    level: str = Query(default=""),
    category: str = Query(default=""),
) -> dict:
    settings = _admin_settings(request)
    payload = ObservabilitySnapshot(settings.platform_url).build(level=level, category=category)
    return jsonable(payload)


def _admin_settings(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    try:
        platform_admin(user.role)
    except WorkflowForbidden as exc:
        raise HTTPException(status_code=403, detail="Only the platform admin can open observability") from exc
    return settings()
