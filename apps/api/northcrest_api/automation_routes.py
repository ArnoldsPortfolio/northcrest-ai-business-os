"""Owner automation schedule. The company comes from the session, never from the body."""

from fastapi import APIRouter, HTTPException, Request
from northcrest_core.automation import AutomationRejected, merge
from northcrest_db.automation_store import AutomationStore
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/automation", tags=["automation"])


class AutomationBody(BaseModel):
    timezone: str | None = None
    morning_briefing_hour: int | None = None
    evening_briefing_hour: int | None = None
    briefings_enabled: bool | None = None
    appointment_reminders_enabled: bool | None = None
    appointment_reminder_offsets_hours: list[int] | None = None
    send_window_start_hour: int | None = None
    send_window_end_hour: int | None = None
    quiet_hours_start_hour: int | None = None
    tenant_id: str | None = None


@router.get("/settings")
def get_automation_settings(request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        settings = AutomationStore(conn).load()
    return jsonable(settings.as_dict())


@router.put("/settings")
def put_automation_settings(body: AutomationBody, request: Request) -> dict:
    user, url = _owner(request)
    reject_body_tenant(body.model_dump(), user)
    with tenant_connection(url, user.tenant_id) as conn:
        store = AutomationStore(conn)
        try:
            saved = store.save(merge(store.load(), body.model_dump()))
        except AutomationRejected as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable({"message": "Automation schedule saved", **saved.as_dict()})


def _owner(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can change the automation schedule")
    return user, settings().database_url
