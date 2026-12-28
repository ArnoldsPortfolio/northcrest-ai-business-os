"""Lead forms and email marketing. Forms and unsubscribe links are public: a private token finds the row, no session is needed."""

import logging
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from northcrest_adapters.email_smtp import SmtpMailer
from northcrest_adapters.lead_writer import PostgresLeadWriter
from northcrest_core.pilot import PilotCapExceeded
from northcrest_db.marketing_store import FormsStore, MarketingStore
from northcrest_db.pilot_usage import capped_mailer
from northcrest_db.session import tenant_connection
from northcrest_sales import marketing
from psycopg.rows import dict_row
from pydantic import BaseModel

from northcrest_api.intake_routes import _base_url
from northcrest_api.serialize import jsonable

router = APIRouter(tags=["marketing"])
log = logging.getLogger(__name__)
DAILY_FORM_LIMIT = 300
_MAX_FORM_BODY = 16 * 1024


class FormBody(BaseModel):
    name: str
    title: str = ""
    intro: str = ""
    ask_phone: bool = True
    ask_message: bool = True
    offer_updates: bool = False
    source: str = ""


class ActiveBody(BaseModel):
    active: bool


class PeopleBody(BaseModel):
    lines: str
    permission: bool = False


class AddressBody(BaseModel):
    mailing_address: str


class CampaignBody(BaseModel):
    name: str
    subject: str
    body: str


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _owner(request: Request):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can use this")
    return user


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc


def _page(title: str, text: str, status: int = 200) -> HTMLResponse:
    html = (
        "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>"
        f"{title}</title><body style='font-family:system-ui;max-width:28rem;margin:4rem auto;padding:0 1rem;color:#0f172a'>"
        f"<h1 style='font-size:1.25rem'>{title}</h1><p style='color:#475569'>{text}</p>"
    )
    return HTMLResponse(html, status_code=status)


# owner: forms ---------------------------------------------------------------------------------------------


def _with_links(request: Request, item: dict) -> dict:
    link = f"{_base_url(request)}/v1/f/{item['token']}"
    return {**item, "link": link, "embed": f'<iframe src="{link}" width="100%" height="560" style="border:0" title="Contact form"></iframe>'}


@router.get("/v1/forms")
def list_forms(request: Request) -> dict:
    user = _owner(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        items = FormsStore(conn).list()
    return jsonable({"items": [_with_links(request, item) for item in items]})


@router.post("/v1/forms")
def create_form(body: FormBody, request: Request) -> dict:
    user = _owner(request)
    fields, reason = marketing.clean_form(body.model_dump())
    if reason:
        raise HTTPException(status_code=422, detail=reason)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        item = FormsStore(conn).create(fields, marketing.new_token())
    return jsonable(_with_links(request, item))


@router.post("/v1/forms/{form_id}/active")
def form_active(form_id: str, body: ActiveBody, request: Request) -> dict:
    user = _owner(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        if not FormsStore(conn).set_active(_uuid(form_id), body.active):
            raise HTTPException(status_code=404, detail="Not found")
    return {"active": body.active}


# public: the form -----------------------------------------------------------------------------------------


def _resolve_form(token: str) -> dict | None:
    if len(token) < 20 or len(token) > 80:
        return None
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        return conn.execute("SELECT * FROM app_resolve_form(%s)", (token,)).fetchone()


@router.get("/v1/f/{token}")
def show_form(token: str, request: Request):
    found = _resolve_form(token)
    if found is None:
        return _page("Form not found", "This form is closed or the link is not right.", 404)
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        store = FormsStore(conn)
        form = store.get(str(found["form_id"]))
        company = store.company()
    if form is None:
        return _page("Form not found", "This form is closed or the link is not right.", 404)
    return HTMLResponse(marketing.form_html(form, company, f"{_base_url(request)}/v1/f/{token}"))


@router.post("/v1/f/{token}")
async def submit_form(token: str, request: Request):
    found = _resolve_form(token)
    if found is None:
        return _page("Form not found", "This form is closed or the link is not right.", 404)
    raw = await request.body()
    if len(raw) > _MAX_FORM_BODY:
        return _page("Too much text", "Please send a shorter message.", 413)
    data = await _read(request, raw)
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        forms = FormsStore(conn)
        form = forms.get(str(found["form_id"]))
        if form is None:
            return _page("Form not found", "This form is closed or the link is not right.", 404)
        fields, reason = marketing.clean_submission(form, data)
        if reason == "bot":
            return _page("Thank you", "We got your message and will be in touch soon.")
        if reason:
            return _page("Almost there", reason, 422)
        if forms.submissions_today(str(found["form_id"])) >= DAILY_FORM_LIMIT:
            return _page("Please try later", "This form is getting a lot of traffic right now. Please try again tomorrow.", 429)
        PostgresLeadWriter(conn).create(fields)
        forms.count_submission(str(found["form_id"]))
        _confirm_by_text(conn, request, fields, form["name"])
        if fields["updates"] and fields["email"]:
            MarketingStore(conn).add_subscribers([(fields["email"], fields["name"])], [marketing.new_token()], f"form: {form['name']}"[:60])
    return _page("Thank you", "We got your message and will be in touch soon.")


def _confirm_by_text(conn, request: Request, fields: dict, form_name: str) -> None:
    """Record the texting consent the visitor ticked, then send the confirmation now. A failure here never changes the thank-you page."""
    from northcrest_db.intake_store import IntakeStore
    from northcrest_sales.intake import clean_phone

    from northcrest_api.intake_routes import _services

    try:
        phone = clean_phone(fields["phone"])
        if fields.get("sms_consent") and phone:
            IntakeStore(conn).record_consent(phone, True, f"web form: {form_name}"[:60], marketing.FORM_TEXT_CONSENT)
        _services(conn, request)[1].run_due()
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("confirmation text after a form failed")


async def _read(request: Request, raw: bytes) -> dict:
    import json
    from urllib.parse import parse_qsl

    if "json" in request.headers.get("content-type", ""):
        try:
            parsed = json.loads(raw.decode() or "{}")
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return dict(parse_qsl(raw.decode(errors="ignore")))


# owner: email marketing -----------------------------------------------------------------------------------


@router.get("/v1/marketing")
def marketing_overview(request: Request) -> dict:
    user = _owner(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        store = MarketingStore(conn)
        out = {**store.settings(), **store.counts(), "campaigns": store.campaigns()}
    out["email_ready"] = SmtpMailer.from_env() is not None
    return jsonable(out)


@router.put("/v1/marketing/settings")
def marketing_settings(body: AddressBody, request: Request) -> dict:
    user = _owner(request)
    address = " ".join(body.mailing_address.split())[:200]
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        MarketingStore(conn).set_address(address)
    return {"mailing_address": address}


@router.post("/v1/marketing/subscribers")
def add_subscribers(body: PeopleBody, request: Request) -> dict:
    user = _owner(request)
    if not body.permission:
        raise HTTPException(status_code=422, detail="Tick the box to confirm these people agreed to hear from you.")
    people, bad = marketing.parse_subscriber_lines(body.lines)
    if len(people) > 2000:
        raise HTTPException(status_code=422, detail="Add up to 2,000 people at a time.")
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        result = MarketingStore(conn).add_subscribers(people, [marketing.new_token() for _ in people], "added by owner")
    return {**result, "not_usable": bad[:10]}


@router.post("/v1/marketing/campaigns")
def create_campaign(body: CampaignBody, request: Request) -> dict:
    user = _owner(request)
    fields, reason = marketing.clean_campaign(body.model_dump())
    if reason:
        raise HTTPException(status_code=422, detail=reason)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        return jsonable(MarketingStore(conn).create_campaign(fields))


def _mailer() -> SmtpMailer:
    mailer = SmtpMailer.from_env()
    if mailer is None:
        raise HTTPException(status_code=503, detail="Email is not set up yet. Add the EMAIL settings in Railway first.")
    return mailer


def _test_unsubscribe_token(store: MarketingStore, email: str) -> str:
    """The test email uses a real subscriber token so the owner can open unsubscribe end to end."""
    found = store.subscriber_by_email(email)
    if found:
        return str(found["token"])
    token = marketing.new_token()
    store.add_subscribers([(email.lower(), "")], [token], "campaign test")
    saved = store.subscriber_by_email(email)
    return str(saved["token"]) if saved else token


@router.post("/v1/marketing/campaigns/{campaign_id}/test")
def send_test(campaign_id: str, request: Request) -> dict:
    """One copy to the owner's own address, so they see exactly what people get."""
    user = _owner(request)
    mailer = _mailer()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        store = MarketingStore(conn)
        campaign = store.campaign(_uuid(campaign_id))
        cfg = store.settings()
        row = conn.execute("SELECT email FROM users WHERE id = %(id)s", {"id": user.user_id}).fetchone()
        token = _test_unsubscribe_token(store, str(row["email"])) if row is not None else ""
        if campaign is None or row is None:
            raise HTTPException(status_code=404, detail="Not found")
        text = marketing.render_email(
            campaign["body"], "", cfg["company"], cfg["mailing_address"] or "(add your mailing address)", f"{_base_url(request)}/v1/unsubscribe/{token}"
        )
        try:
            capped_mailer(mailer, conn).send(str(row["email"]), f"[Test] {campaign['subject']}", text)
        except PilotCapExceeded as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        except Exception as exc:
            log.exception("test campaign send failed")
            raise HTTPException(status_code=502, detail="The test email did not go through.") from exc
        return {"sent_to": str(row["email"])}


@router.post("/v1/marketing/campaigns/{campaign_id}/send")
def send_campaign(campaign_id: str, request: Request) -> dict:
    """Sends to the next batch of subscribed people. Press again for the next batch if the list is longer."""
    user = _owner(request)
    mailer = _mailer()
    base = _base_url(request)
    sent = failed = 0
    capped_hit = None
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        store = MarketingStore(conn)
        cfg = store.settings()
        if not cfg["mailing_address"]:
            raise HTTPException(status_code=422, detail="Add your company's mailing address first. Every marketing email must carry it.")
        campaign = store.campaign(_uuid(campaign_id))
        if campaign is None:
            raise HTTPException(status_code=404, detail="Not found")
        if campaign["status"] == "sent":
            raise HTTPException(status_code=409, detail="This campaign already went to everyone on the list.")
        batch = store.waiting(campaign["id"], marketing.MAX_BATCH)
        capped = capped_mailer(mailer, conn)
        for person in batch:
            text = marketing.render_email(
                campaign["body"], person["full_name"], cfg["company"], cfg["mailing_address"], f"{base}/v1/unsubscribe/{person['token']}"
            )
            try:
                capped.send(person["email"], campaign["subject"], text)
                store.record_send(campaign["id"], person["id"], True)
                sent += 1
            except PilotCapExceeded as exc:
                capped_hit = exc
                break
            except Exception:
                log.exception("campaign send failed")
                store.record_send(campaign["id"], person["id"], False)
                failed += 1
        remaining = bool(store.waiting(campaign["id"], 1))
        store.finish_batch(campaign["id"], sent, failed, remaining)
    if capped_hit is not None:
        raise HTTPException(status_code=429, detail=str(capped_hit))
    return {"sent": sent, "failed": failed, "more_waiting": remaining}


# public: unsubscribe --------------------------------------------------------------------------------------


def _resolve_unsub(token: str) -> dict | None:
    if len(token) < 20 or len(token) > 80:
        return None
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        return conn.execute("SELECT * FROM app_resolve_unsubscribe(%s)", (token,)).fetchone()


@router.get("/v1/unsubscribe/{token}")
def unsubscribe_page(token: str):
    if _resolve_unsub(token) is None:
        return _page("Link not found", "This unsubscribe link is not valid.", 404)
    return HTMLResponse(
        "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>Unsubscribe</title>"
        "<body style='font-family:system-ui;max-width:28rem;margin:4rem auto;padding:0 1rem'>"
        "<h1 style='font-size:1.25rem'>Unsubscribe</h1><p>Stop getting marketing email from this company?</p>"
        "<form method='post'><button style='padding:.7rem 1.2rem;border:0;border-radius:.5rem;"
        "background:#0f172a;color:#fff;font:inherit'>Yes, unsubscribe me</button></form>"
    )


@router.post("/v1/unsubscribe/{token}")
def unsubscribe(token: str):
    found = _resolve_unsub(token)
    if found is None:
        return _page("Link not found", "This unsubscribe link is not valid.", 404)
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        MarketingStore(conn).unsubscribe(str(found["subscriber_id"]))
    return _page("You are unsubscribed", "You will not get any more marketing email from this company.")
