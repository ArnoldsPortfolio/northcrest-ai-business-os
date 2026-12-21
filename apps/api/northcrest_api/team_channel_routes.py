"""Department channels and internal threads. The company comes from the session."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.pilot_usage import PilotUsage
from northcrest_db.session import tenant_connection
from northcrest_db.team_channel_store import TeamChannelStore
from northcrest_team.channels import TeamChannels
from northcrest_team.errors import TeamConflict, TeamForbidden, TeamNotFound, TeamRejected
from northcrest_team.sms import TeamSmsFallback
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/team", tags=["team-channels"])


class ChannelBody(BaseModel):
    name: str
    tenant_id: str | None = None


class MessageBody(BaseModel):
    body: str
    tenant_id: str | None = None


class SmsFallbackBody(BaseModel):
    phone: str = ""
    sms_fallback_enabled: bool
    tenant_id: str | None = None


@router.get("/channels")
def list_channels(request: Request) -> dict:
    return _run(request, lambda user, desk: desk.list_channels(user.role))


@router.post("/channels", status_code=201)
def create_channel(body: ChannelBody, request: Request) -> dict:
    def action(user, desk: TeamChannels):
        reject_body_tenant(body.model_dump(), user)
        return desk.create_channel(user.role, user.user_id, body.name)

    return _run(request, action)


@router.get("/threads/{entity_type}/{entity_id}/messages")
def list_messages(entity_type: str, entity_id: str, request: Request) -> dict:
    checked = _uuid(entity_id)
    return _run(request, lambda user, desk: desk.messages(user.role, entity_type, checked))


@router.post("/threads/{entity_type}/{entity_id}/messages", status_code=201)
def post_message(entity_type: str, entity_id: str, body: MessageBody, request: Request) -> dict:
    checked = _uuid(entity_id)

    def action(user, desk: TeamChannels):
        reject_body_tenant(body.model_dump(), user)
        return desk.post(user.role, user.user_id, user.full_name, entity_type, checked, body.body)

    return _run(request, action)


@router.put("/members/{member_id}/sms-fallback")
def save_sms_fallback(member_id: str, body: SmsFallbackBody, request: Request) -> dict:
    checked = _uuid(member_id)

    def action(user, desk: TeamChannels):
        reject_body_tenant(body.model_dump(), user)
        return desk.save_sms(user.role, user.user_id, checked, body.phone, body.sms_fallback_enabled)

    return _run(request, action)


def build_channels(conn) -> TeamChannels:
    from northcrest_team import sms as sms_mod

    from northcrest_api.intake_routes import sms_provider

    fallback = TeamSmsFallback(sms_provider(), PilotUsage(conn), sms_mod.utc_now)
    return TeamChannels(TeamChannelStore(conn), fallback)


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = action(user, build_channels(conn))
    except TeamForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TeamRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TeamNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TeamConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return jsonable(result)


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
