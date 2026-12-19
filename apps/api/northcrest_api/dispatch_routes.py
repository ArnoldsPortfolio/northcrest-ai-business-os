"""Dispatch calendar HTTP. The tenant comes from the session cookie."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.dispatch_store import DispatchCalendarStore
from northcrest_db.session import tenant_connection
from northcrest_dispatch.errors import DispatchForbidden, DispatchNotFound, DispatchRejected
from northcrest_dispatch.service import DispatchCalendar
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/dispatch", tags=["dispatch"])


class MeetingBody(BaseModel):
    title: str
    notes: str = ""
    location: str = ""
    starts_at: str
    ends_at: str
    calendar: str | None = None
    category: str | None = None
    tenant_id: str | None = None


class TaskBody(BaseModel):
    title: str
    due_at: str = ""
    tenant_id: str | None = None


class MoveBody(BaseModel):
    starts_at: str
    ends_at: str
    tenant_id: str | None = None


class GoalBody(BaseModel):
    title: str
    detail: str = ""
    year: int
    quarter: int
    status: str = "planned"
    progress: int = 0
    tenant_id: str | None = None


class TabsBody(BaseModel):
    tabs: list[str]
    default_tab: str
    tenant_id: str | None = None


@router.get("/calendar")
def calendar(request: Request, anchor: str, view: str = "week") -> dict:
    return _run(request, None, lambda calendar, user: calendar.board(user.role, user.user_id, anchor, view))


@router.get("/tabs")
def get_tabs(request: Request) -> dict:
    return _run(request, None, lambda calendar, user: calendar.tabs(user.role))


@router.put("/tabs")
def put_tabs(body: TabsBody, request: Request) -> dict:
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.save_tabs(user.role, body.tabs, body.default_tab))


@router.post("/meetings")
def create_meeting(body: MeetingBody, request: Request) -> dict:
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.create_meeting(user.role, user.user_id, _meeting_raw(body)))


@router.patch("/meetings/{meeting_id}")
def update_meeting(meeting_id: str, body: MeetingBody, request: Request) -> dict:
    checked = _record_id(meeting_id)
    payload = body.model_dump()
    return _run(
        request,
        payload,
        lambda calendar, user: calendar.update_meeting(user.role, user.user_id, checked, _meeting_raw(body)),
    )


@router.post("/tasks/{task_id}/done")
def finish_task(task_id: str, request: Request) -> dict:
    checked = _record_id(task_id)
    return _run(request, None, lambda calendar, user: calendar.complete_task(user.role, checked))


@router.delete("/meetings/{meeting_id}")
def delete_meeting(meeting_id: str, request: Request) -> dict:
    checked = _record_id(meeting_id)
    return _run(request, None, lambda calendar, user: calendar.delete_meeting(user.role, user.user_id, checked))


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, request: Request) -> dict:
    checked = _record_id(goal_id)
    return _run(request, None, lambda calendar, user: calendar.delete_goal(user.role, checked))


@router.post("/tasks")
def create_task(body: TaskBody, request: Request) -> dict:
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.create_task(user.role, user.user_id, _task_raw(body)))


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, body: TaskBody, request: Request) -> dict:
    checked = _record_id(task_id)
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.update_task(user.role, checked, _task_raw(body)))


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, request: Request) -> dict:
    checked = _record_id(task_id)
    return _run(request, None, lambda calendar, user: calendar.delete_task(user.role, checked))


@router.post("/jobs/{appointment_id}/move")
def move_job(appointment_id: str, body: MoveBody, request: Request) -> dict:
    checked = _record_id(appointment_id)
    payload = body.model_dump()
    starts, ends = _instant(body.starts_at), _instant(body.ends_at)
    return _run(request, payload, lambda calendar, user: calendar.move_job(user.role, checked, starts, ends))


@router.post("/jobs/{appointment_id}/cancel")
def cancel_job(appointment_id: str, request: Request) -> dict:
    checked = _record_id(appointment_id)
    return _run(request, None, lambda calendar, user: calendar.cancel_job(user.role, checked))


@router.post("/goals")
def create_goal(body: GoalBody, request: Request) -> dict:
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.create_goal(user.role, user.user_id, payload))


@router.patch("/goals/{goal_id}")
def update_goal(goal_id: str, body: GoalBody, request: Request) -> dict:
    checked = _record_id(goal_id)
    payload = body.model_dump()
    return _run(request, payload, lambda calendar, user: calendar.update_goal(user.role, checked, payload))


def _task_raw(body: TaskBody) -> dict:
    return {"title": body.title, "due_at": _instant(body.due_at) if body.due_at else None}


def _meeting_raw(body: MeetingBody) -> dict:
    return {
        "title": body.title,
        "notes": body.notes,
        "location": body.location,
        "starts_at": _instant(body.starts_at),
        "ends_at": _instant(body.ends_at),
        "calendar": body.calendar,
        "category": body.category,
    }


def _instant(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Times must be ISO 8601") from None
    return parsed


def _run(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(DispatchCalendar(DispatchCalendarStore(conn)), user)
    except DispatchNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DispatchForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except DispatchRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="The dispatch calendar returned an unexpected response")
    return payload


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    return user, settings().database_url


def _record_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
