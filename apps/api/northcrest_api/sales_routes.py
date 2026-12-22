"""Sales board HTTP. The tenant comes from the session cookie."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.dispatch_store import DispatchCalendarStore
from northcrest_db.sales_store import SalesStore
from northcrest_db.session import tenant_connection
from northcrest_dispatch.service import DispatchCalendar
from northcrest_sales.appointments import SalesAppointments
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.service import SalesDesk
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/sales", tags=["sales"])


class StageBody(BaseModel):
    stage: str
    lost_reason: str = ""
    tenant_id: str | None = None


class OwnerBody(BaseModel):
    user_id: str
    tenant_id: str | None = None


class LinkBody(BaseModel):
    lead_id: str
    tenant_id: str | None = None


@router.get("")
def board(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board(user.role))


@router.get("/companies")
def companies(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.companies(user.role))


@router.get("/customers")
def customers(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.customers(user.role))


@router.get("/calendar")
def calendar(request: Request, anchor: str, view: str = "week") -> dict:
    user, database_url = _session(request)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            dispatch = DispatchCalendar(DispatchCalendarStore(conn))
            result = SalesAppointments(dispatch).calendar(user.role, user.user_id, anchor, view)
    except SalesForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SalesRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Sales returned an unexpected response")
    return payload


@router.post("/leads/{lead_id}/stage")
def move(lead_id: str, body: StageBody, request: Request) -> dict:
    checked = _record_id(lead_id)
    return _run(request, body.model_dump(), lambda desk, user: desk.move(user.role, checked, body.stage, body.lost_reason))


@router.post("/leads/{lead_id}/owner")
def assign(lead_id: str, body: OwnerBody, request: Request) -> dict:
    checked = _record_id(lead_id)
    owner = _record_id(body.user_id)
    return _run(request, body.model_dump(), lambda desk, user: desk.assign(user.role, checked, owner))


@router.post("/quotes/{quote_id}/lead")
def link(quote_id: str, body: LinkBody, request: Request) -> dict:
    quote = _record_id(quote_id)
    lead = _record_id(body.lead_id)
    return _run(request, body.model_dump(), lambda desk, user: desk.link_quote(user.role, quote, lead))


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    return current_user(request), settings().database_url


def _run(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(SalesDesk(SalesStore(conn)), user)
    except SalesNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SalesForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SalesRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Sales returned an unexpected response")
    return payload


def _record_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
