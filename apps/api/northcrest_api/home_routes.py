"""The Home page cards: revenue against the monthly goal, what is coming up, and the live lead feed."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.home_store import PostgresHome
from northcrest_db.session import tenant_connection
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/home", tags=["home"])


class GoalBody(BaseModel):
    amount: float | None = None


def _user(request: Request, owner_only: bool = False):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    allowed = ("owner",) if owner_only else ("owner", "admin", "dispatcher", "platform_admin")
    if user.role not in allowed:
        raise HTTPException(status_code=403, detail="Not allowed for this role")
    return user, settings().database_url


@router.get("/overview")
def overview(request: Request) -> dict:
    user, url = _user(request)
    with tenant_connection(url, user.tenant_id) as conn:
        picture = PostgresHome(conn).overview(datetime.now(timezone.utc))
    if user.role != "owner":
        picture["month"] = {"revenue": None, "sales": None, "new_leads": picture["month"]["new_leads"], "goal": None, "percent_of_goal": None}
    if user.role not in ("owner", "admin", "dispatcher", "platform_admin"):
        picture["lead_feed"] = []
    return jsonable(picture)


@router.put("/revenue-goal")
def set_goal(body: GoalBody, request: Request) -> dict:
    user, url = _user(request, owner_only=True)
    try:
        amount = None if body.amount is None else Decimal(str(body.amount)).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise HTTPException(status_code=422, detail="That is not a number") from exc
    if amount is not None and not (0 < amount <= Decimal("1000000000")):
        raise HTTPException(status_code=422, detail="Use an amount above zero")
    with tenant_connection(url, user.tenant_id) as conn:
        PostgresHome(conn).set_goal(amount)
    return {"goal": None if amount is None else str(amount)}
