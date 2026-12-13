"""Owner governance routes. The tenant id comes from the session cookie only."""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.session import tenant_connection
from northcrest_governance.errors import GovernanceForbidden, GovernanceRejected
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.assistant_wiring import build_governance
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/governance", tags=["governance"])


class DocumentBody(BaseModel):
    kind: str
    title: str
    body: str
    tenant_id: str | None = None


class TermBody(BaseModel):
    term: str
    tenant_id: str | None = None


class KillBody(BaseModel):
    killed: bool
    reason: str = ""
    tenant_id: str | None = None


class AgentKillBody(BaseModel):
    agent_key: str
    killed: bool
    reason: str = ""
    tenant_id: str | None = None


class MoneyBody(BaseModel):
    amount: str
    tenant_id: str | None = None


class RatesBody(BaseModel):
    input_rate_per_million: str
    output_rate_per_million: str
    tenant_id: str | None = None


@router.get("/desk")
def desk(request: Request) -> dict:
    return _owner(request, lambda service, _user: service.desk())


@router.post("/policies")
def add_policy(body: DocumentBody, request: Request) -> dict:
    return _owner(request, lambda service, user: _version(service.add_document(user.role, body.kind, body.title, body.body)), body.model_dump())


@router.post("/terms")
def add_term(body: TermBody, request: Request) -> dict:
    def action(service, user):
        row = service.propose_term("owner", body.term)
        return _term(service.approve_term(user.role, row.id, user.user_id))

    return _owner(request, action, body.model_dump())


@router.post("/terms/{term_id}/approve")
def approve_term(term_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _term(service.approve_term(user.role, term_id, user.user_id)))


@router.post("/terms/{term_id}/reject")
def reject_term(term_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _term(service.reject_term(user.role, term_id, user.user_id)))


@router.post("/lessons/{lesson_id}/approve")
def approve_lesson(lesson_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _lesson(service.approve_lesson(user.role, lesson_id, user.user_id)))


@router.post("/lessons/{lesson_id}/reject")
def reject_lesson(lesson_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _lesson(service.reject_lesson(user.role, lesson_id, user.user_id)))


@router.post("/controls/tenant-kill")
def tenant_kill(body: KillBody, request: Request) -> dict:
    def action(service, user):
        service.set_tenant_kill(user.role, body.killed, body.reason)
        return {"ok": True}

    return _owner(request, action, body.model_dump())


@router.post("/controls/agent-kill")
def agent_kill(body: AgentKillBody, request: Request) -> dict:
    def action(service, user):
        service.set_agent_kill(user.role, body.agent_key, body.killed, body.reason)
        return {"ok": True}

    return _owner(request, action, body.model_dump())


@router.post("/controls/cost-cap")
def cost_cap(body: MoneyBody, request: Request) -> dict:
    def action(service, user):
        service.set_cost_cap(user.role, _decimal(body.amount))
        return {"ok": True}

    return _owner(request, action, body.model_dump())


@router.post("/controls/rates")
def rates(body: RatesBody, request: Request) -> dict:
    def action(service, user):
        service.set_rates(user.role, _decimal(body.input_rate_per_million), _decimal(body.output_rate_per_million))
        return {"ok": True}

    return _owner(request, action, body.model_dump())


@router.post("/quarantine/{item_id}/release")
def release_quarantine(item_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _done(service.release_quarantine(user.role, item_id)))


@router.post("/quarantine/{item_id}/discard")
def discard_quarantine(item_id: str, request: Request) -> dict:
    return _owner(request, lambda service, user: _done(service.discard_quarantine(user.role, item_id)))


@router.post("/actions/{action_id}/retract")
def retract(action_id: str, request: Request) -> dict:
    def action(service, user):
        _ = user
        result = service.retract(action_id)
        return {"action_id": result.action_id, "status": result.status, "compensating_kind": result.compensating_kind, "alerted": result.alerted}

    return _owner(request, action)


def _owner(request: Request, action, body: dict | None = None) -> dict:
    user, database_url = _session(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can change governing policy")
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            payload = action(build_governance(conn), user)
    except GovernanceForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except GovernanceRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(payload)


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    return user, settings().database_url


def _decimal(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise GovernanceRejected("Amount must be a number") from exc


def _version(row) -> dict:
    return {"version": row.version, "reason": row.reason}


def _term(row) -> dict:
    return {"id": row.id, "term": row.term, "status": row.status, "proposed_by": row.proposed_by}


def _lesson(row) -> dict:
    return {"id": row.id, "status": row.status, "policy_version": row.policy_version, "proposed_rule": row.proposed_rule}


def _done(_value) -> dict:
    return {"ok": True}
