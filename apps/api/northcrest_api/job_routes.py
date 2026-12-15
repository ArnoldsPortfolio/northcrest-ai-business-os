"""Job status. The company comes from the session."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.repositories import DeskRepository
from northcrest_db.session import tenant_connection
from northcrest_team.errors import TeamForbidden, TeamNotFound, TeamRejected
from northcrest_team.jobs import JobStatus
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(tags=["jobs"])
_STATUS = JobStatus()


class StatusBody(BaseModel):
    status: str
    tenant_id: str | None = None


@router.post("/v1/jobs/{job_id}/status")
def update_status(job_id: str, body: StatusBody, request: Request) -> dict:
    checked = _uuid(job_id)
    from northcrest_tenancy.binding import reject_body_tenant

    from northcrest_api.main import current_user, settings

    user = current_user(request)
    reject_body_tenant(body.model_dump(), user)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = _STATUS.update(user.role, user.user_id, checked, body.status, DeskRepository(conn))
    except TeamForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TeamRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TeamNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return jsonable(result)


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
