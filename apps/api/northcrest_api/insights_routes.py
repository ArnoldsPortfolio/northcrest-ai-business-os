"""Owner insights: the daily briefing, inbox triage, money, sales, reviews and vendors. Reads only, except adding a vendor."""

from datetime import datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_adapters.insights_read import PostgresInsights, clean_vendor
from northcrest_assistant import insights
from northcrest_db.session import tenant_connection
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/insights", tags=["insights"])


class VendorBody(BaseModel):
    name: str
    category: str = ""
    contact_email: str = ""
    monthly_cost: float = 0
    contract_end: str = ""
    notes: str = ""


def _owner(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can see this")
    return user, settings().database_url


def _picture(read: PostgresInsights, now: datetime) -> dict:
    today = now.date()
    inbox = insights.triage(read.inbound_messages(60))
    fin = insights.finance(read.open_invoices(), read.paid_since(now - timedelta(days=30)), today)
    sal = insights.sales(read.open_leads(), now)
    rep = insights.reputation(read.reviews())
    vend = insights.vendor_watch(read.vendors(), today)
    recs = insights.recommendations(fin, sal, rep, inbox, vend)
    return {"inbox": inbox, "finance": fin, "sales": sal, "reputation": rep, "vendors": vend, "recommendations": recs}


@router.get("/overview")
def overview(request: Request) -> dict:
    user, url = _owner(request)
    now = datetime.now(timezone.utc)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    with tenant_connection(url, user.tenant_id) as conn:
        read = PostgresInsights(conn)
        picture = _picture(read, now)
        meetings = read.meeting_titles(start, start + timedelta(days=1))
        tasks = read.open_task_titles()
    kind = "morning" if now.hour < 15 else "evening"
    return jsonable(
        {
            "briefing": {"kind": kind, "text": insights.briefing(kind, picture["recommendations"], meetings, tasks)},
            "recommendations": picture["recommendations"],
            "meetings": meetings,
            "tasks": tasks,
            "owed": picture["finance"]["owed"],
            "paid_30d": picture["finance"]["paid_30d"],
            "open_leads": picture["sales"]["open"],
            "unread": len(picture["inbox"]),
        }
    )


@router.get("/details")
def details(request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        picture = _picture(PostgresInsights(conn), datetime.now(timezone.utc))
    picture["inbox"] = picture["inbox"][:30]
    return jsonable(picture)


@router.get("/vendors")
def vendors(request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        read = PostgresInsights(conn)
        rows = read.vendors()
    return jsonable({"items": rows, "watch": insights.vendor_watch(rows, datetime.now(timezone.utc).date())})


@router.post("/vendors")
def add_vendor(body: VendorBody, request: Request) -> dict:
    user, url = _owner(request)
    fields, reason = clean_vendor(body.model_dump())
    if reason:
        raise HTTPException(status_code=400, detail=reason)
    with tenant_connection(url, user.tenant_id) as conn:
        return jsonable(PostgresInsights(conn).add_vendor(fields))


@router.post("/vendors/{vendor_id}/end")
def end_vendor(vendor_id: str, request: Request) -> dict:
    user, url = _owner(request)
    try:
        UUID(vendor_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc
    with tenant_connection(url, user.tenant_id) as conn:
        if not PostgresInsights(conn).end_vendor(vendor_id):
            raise HTTPException(status_code=404, detail="Not found")
    return {"ended": True}
