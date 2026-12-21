"""Owner insights: the daily briefing, inbox triage, money, sales, reviews and vendors. Reads only, except adding a vendor."""

from datetime import datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from northcrest_adapters.action_log import PostgresActionLog
from northcrest_adapters.briefing_email import PostgresBriefingEmail
from northcrest_adapters.briefing_store import ensure_briefing
from northcrest_adapters.insights_read import PostgresInsights, clean_vendor
from northcrest_assistant import insights
from northcrest_db.automation_store import AutomationStore
from northcrest_db.export_store import PostgresDataExport
from northcrest_db.session import tenant_connection
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/insights", tags=["insights"])


class MatchBody(BaseModel):
    payment_id: str
    invoice_id: str


class EmailBody(BaseModel):
    enabled: bool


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


@router.get("/overview")
def overview(request: Request) -> dict:
    user, url = _owner(request)
    now = datetime.now(timezone.utc)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    with tenant_connection(url, user.tenant_id) as conn:
        read = PostgresInsights(conn)
        picture = insights.build_picture(read, now)
        stored = ensure_briefing(conn, now)  # the worker normally wrote this already
        meetings = read.meeting_titles(start, start + timedelta(days=1))
        tasks = read.open_task_titles()
        morning = AutomationStore(conn).load().morning_briefing_hour
    kind = stored["kind"] if stored else "morning"
    text = stored["body"] if stored else f"Your briefing is written from {morning}:00 your time."
    return jsonable(
        {
            "briefing": {"kind": kind, "text": text},
            "recommendations": picture["recommendations"],
            "meetings": meetings,
            "tasks": tasks,
            "owed": picture["finance"]["owed"],
            "paid_30d": picture["finance"]["paid_30d"],
            "open_leads": picture["sales"]["open"],
            "unread": len(picture["inbox"]),
        }
    )


@router.get("/model-usage")
def model_usage(request: Request, days: int = 7) -> dict:
    """Measured language-model use for this company: calls and tokens per chat turn. No message text is stored."""
    user, url = _owner(request)
    from northcrest_db.usage_store import PostgresModelUsage

    with tenant_connection(url, user.tenant_id) as conn:
        return jsonable(PostgresModelUsage(conn).summary(days))


@router.get("/details")
def details(request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        picture = insights.build_picture(PostgresInsights(conn), datetime.now(timezone.utc))
    picture["inbox"] = picture["inbox"][:30]
    return jsonable(picture)


@router.get("/briefing-email")
def briefing_email(request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        return {"enabled": PostgresBriefingEmail(conn).enabled(user.user_id)}


@router.put("/briefing-email")
def set_briefing_email(body: EmailBody, request: Request) -> dict:
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        PostgresBriefingEmail(conn).set_enabled(user.user_id, body.enabled)
    return {"enabled": body.enabled}


@router.post("/reconcile")
def reconcile_payment(body: MatchBody, request: Request) -> dict:
    """The owner's own click is the approval: a payment is tied to one invoice, and the move goes in the ledger."""
    user, url = _owner(request)
    try:
        UUID(body.payment_id)
        UUID(body.invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc
    with tenant_connection(url, user.tenant_id) as conn:
        reason = PostgresInsights(conn).apply_payment(body.payment_id, body.invoice_id)
        state = "failed" if reason else "completed"
        PostgresActionLog(conn).record(
            {
                "tool": "match_payment",
                "level": 3,
                "approval": "owner_request",
                "summary": "Matched a payment to an invoice",
                "args": body.model_dump(),
                "state": state,
                "error": reason,
                "actor": user.user_id,
                "agent_key": "owner",
            }
        )
    if reason:
        raise HTTPException(status_code=400, detail=reason)
    return {"matched": True}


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


@router.get("/export")
def export_data(request: Request) -> Response:
    """The owner downloads everything the company holds as one ZIP of CSV files, and the download is written to the ledger."""
    user, url = _owner(request)
    with tenant_connection(url, user.tenant_id) as conn:
        data, counts = PostgresDataExport(conn).build_zip()
        PostgresActionLog(conn).record(
            {
                "tool": "export_data",
                "level": 3,
                "approval": "owner_request",
                "summary": "Downloaded all company data",
                "args": {"files": counts},
                "state": "completed",
                "actor": user.user_id,
                "agent_key": "owner",
            }
        )
    name = f"northcrest-export-{datetime.now(timezone.utc):%Y-%m-%d}.zip"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
