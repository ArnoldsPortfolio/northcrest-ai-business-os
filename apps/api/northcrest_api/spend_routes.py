"""Marketing spend HTTP. The tenant comes from the session cookie."""

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.session import tenant_connection
from northcrest_db.spend_store import SpendStore
from northcrest_spend.errors import SpendForbidden, SpendRejected
from northcrest_spend.service import SpendDesk
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/spend", tags=["spend"])


class SpendBody(BaseModel):
    channel: str
    campaign: str = ""
    spent_on: str
    amount: str
    note: str = ""
    external_id: str = ""
    tenant_id: str | None = None


@router.get("")
def listing(request: Request, start: str = "", end: str = "") -> dict:
    return _run(request, None, lambda desk, user: desk.list(user.role, start or None, end or None))


@router.post("")
def add(body: SpendBody, request: Request) -> dict:
    return _run(
        request,
        body.model_dump(),
        lambda desk, user: desk.add(user.role, user.user_id, body.channel, body.campaign, body.spent_on, body.amount, body.note, body.external_id),
    )


def _run(request: Request, body: dict | None, action) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            result = action(SpendDesk(SpendStore(conn)), user)
    except SpendForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SpendRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(result)
