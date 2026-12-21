"""Signed-in desk feedback. Tenant and user come from the session, never from the body."""

import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from northcrest_adapters.email_smtp import SmtpMailer
from northcrest_adapters.feedback_mail import feedback_alert, send_best_effort
from northcrest_core.feedback import FeedbackDraft, FeedbackRejected
from northcrest_db.feedback_store import FeedbackStore
from northcrest_db.session import tenant_connection
from northcrest_tenancy.binding import reject_body_tenant
from pydantic import BaseModel

from northcrest_api.rate_limit import enforce
from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/feedback", tags=["feedback"])
_MAX_BODY = 16 * 1024
_COMPANY_READERS = frozenset({"owner", "platform_admin"})


class FeedbackBody(BaseModel):
    rating: int | None = None
    category: str = "general"
    message: str = ""
    tenant_id: str | None = None
    user_id: str | None = None


@router.post("", status_code=201)
async def submit_feedback(request: Request, background: BackgroundTasks) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    enforce(request, "feedback", user.user_id)
    body = await _read_body(request)
    reject_body_tenant(body.model_dump(), user)
    draft = _draft(body)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        store = FeedbackStore(conn)
        saved = store.insert(user.user_id, draft.rating, draft.category, draft.message)
        company = store.company_name()
    _queue_alert(background, saved, user.full_name, company)
    return jsonable({"item": saved})


@router.get("")
def list_feedback(request: Request) -> dict:
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        store = FeedbackStore(conn)
        items = store.list_for_company() if user.role in _COMPANY_READERS else store.list_for_user(user.user_id)
    return jsonable({"items": items, "scope": "company" if user.role in _COMPANY_READERS else "mine"})


async def _read_body(request: Request) -> FeedbackBody:
    raw = await request.body()
    if len(raw) > _MAX_BODY:
        raise HTTPException(status_code=413, detail="That is too much text")
    try:
        return FeedbackBody.model_validate_json(raw or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="The form could not be read") from None


def _draft(body: FeedbackBody) -> FeedbackDraft:
    try:
        return FeedbackDraft.from_raw(body.model_dump())
    except FeedbackRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _queue_alert(background: BackgroundTasks, saved: dict, author_name: str, company: str) -> None:
    alert_to = os.environ.get("APPLICATION_ALERT_EMAIL", "").strip()
    if not alert_to:
        return
    subject, text = feedback_alert(saved, author_name, company, _url("/feedback"))
    background.add_task(send_best_effort, SmtpMailer.from_env(), alert_to, subject, text)


def _url(path: str) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return f"{base}{path}" if base else ""
