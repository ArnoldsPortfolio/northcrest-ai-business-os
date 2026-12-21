"""Team invitations. The company comes from the session, except when a token is claimed."""

import os
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response
from northcrest_adapters.email_smtp import SmtpMailer
from northcrest_adapters.invite_mail import DeskInviteMail
from northcrest_core.pilot import PilotCapExceeded
from northcrest_db.session import tenant_connection
from northcrest_db.team_store import InviteClaimStore, TeamStore
from northcrest_team.errors import TeamConflict, TeamForbidden, TeamNotFound, TeamRejected
from northcrest_team.service import TeamDesk
from northcrest_tenancy.binding import bind_staff, reject_body_tenant
from psycopg.errors import CheckViolation
from pydantic import BaseModel

from northcrest_api.auth import issue_token, set_session_cookie
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/team", tags=["team"])
_DESK = TeamDesk()


class InviteBody(BaseModel):
    email: str
    role: str
    full_name: str = ""
    tenant_id: str | None = None


class RoleBody(BaseModel):
    role: str
    tenant_id: str | None = None


class AcceptBody(BaseModel):
    token: str
    password: str
    full_name: str = ""
    tenant_id: str | None = None


@router.get("")
def directory(request: Request) -> dict:
    return _company(request, lambda user, store, _mail: _DESK.directory(user.role, store))


@router.post("/invites", status_code=201)
def invite(body: InviteBody, request: Request) -> dict:
    def action(user, store, mail):
        reject_body_tenant(body.model_dump(), user)
        created = _DESK.invite(user.role, user.user_id, body.email, body.role, body.full_name, store, mail)
        path = str(created.pop("accept_path", "") or "")
        created["accept_url"] = mail.accept_url(path) if path else ""
        created["emailed"] = SmtpMailer.from_env() is not None
        return created

    return _company(request, action)


@router.post("/invites/{invite_id}/revoke")
def revoke(invite_id: str, request: Request) -> dict:
    checked = _uuid(invite_id)
    return _company(request, lambda user, store, _mail: _DESK.revoke(user.role, checked, store))


@router.patch("/members/{user_id}")
def change_role(user_id: str, body: RoleBody, request: Request) -> dict:
    checked = _uuid(user_id)

    def action(user, store, _mail):
        reject_body_tenant(body.model_dump(), user)
        return _DESK.change_role(user.role, user.user_id, checked, body.role, store)

    return _company(request, action)


@router.delete("/members/{user_id}")
def remove(user_id: str, request: Request) -> dict:
    checked = _uuid(user_id)
    return _company(request, lambda user, store, _mail: _DESK.remove(user.role, user.user_id, checked, store))


@router.post("/accept")
def accept(body: AcceptBody, request: Request, response: Response) -> dict:
    _ = body.tenant_id
    try:
        claimed = _claim(body)
    except TeamRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    trusted = bind_staff(
        tenant_id=claimed["tenant_id"],
        user_id=claimed["user_id"],
        role=claimed["role"],
        full_name=claimed["full_name"],
    )
    from northcrest_api.main import _live_user, settings

    _trusted, version = _live_user(trusted.user_id)
    set_session_cookie(response, request, issue_token(trusted, settings().session_secret, session_version=version))
    return {"full_name": trusted.full_name, "role": trusted.role}


def _claim(body: AcceptBody) -> dict:
    from psycopg.rows import dict_row

    from northcrest_api.main import settings

    with psycopg.connect(settings().database_url, row_factory=dict_row) as conn:
        claimed = _DESK.accept(body.token, body.password, body.full_name, InviteClaimStore(conn))
        conn.commit()
    return claimed


def _company(request: Request, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            mail = DeskInviteMail(conn, SmtpMailer.from_env(), os.environ.get("PUBLIC_BASE_URL", "").strip())
            result = action(user, TeamStore(conn), mail)
    except TeamForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TeamRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TeamNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except TeamConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CheckViolation as exc:
        raise HTTPException(status_code=409, detail="This company needs at least one owner.") from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return jsonable(result)


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
