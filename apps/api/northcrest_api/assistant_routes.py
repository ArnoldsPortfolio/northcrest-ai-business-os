"""Personal Assistant Agent HTTP routes. The tenant comes from the session cookie."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_assistant.access import AssistantAccess
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound, AssistantRejected
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.assistant_wiring import build_assistant
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


class ThreadBody(BaseModel):
    channel: str = "text"
    tenant_id: str | None = None


class MessageBody(BaseModel):
    text: str
    modality: str = "text"
    tenant_id: str | None = None


@router.get("/status")
def assistant_status(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.status(user.role))


@router.get("/threads")
def list_threads(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.list_threads(user.role, user.user_id))


@router.post("/threads")
def create_thread(body: ThreadBody, request: Request) -> dict:
    payload = body.model_dump()
    return _call(request, payload, lambda service, user: service.open_thread(user.role, user.user_id, body.channel))


@router.get("/threads/{thread_id}")
def get_thread(thread_id: str, request: Request) -> dict:
    checked = _thread_id(thread_id)
    return _call(request, None, lambda service, user: service.thread(user.role, user.user_id, checked))


@router.post("/threads/{thread_id}/messages")
def send_message(thread_id: str, body: MessageBody, request: Request) -> dict:
    checked = _thread_id(thread_id)
    payload = body.model_dump()
    return _call(
        request,
        payload,
        lambda service, user: service.send(user.role, user.user_id, checked, body.text, body.modality),
    )


@router.get("/suggestions")
def list_suggestions(request: Request) -> dict:
    return _call(request, None, lambda service, user: service.suggestions(user.role))


def _call(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    _guard(user.role)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(build_assistant(conn), user)
    except AssistantNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AssistantForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AssistantRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="The Personal Assistant Agent returned an unexpected response")
    return payload


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    return user, settings().database_url


def _guard(role: str) -> None:
    detail = AssistantAccess().refusal(role)
    if detail is None:
        return
    raise HTTPException(status_code=403, detail=detail)


def _thread_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Thread not found") from None
