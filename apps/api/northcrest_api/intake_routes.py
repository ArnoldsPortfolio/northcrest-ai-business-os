"""Lead intake and texting HTTP.

Staff routes use the session cookie. The webhook routes are public: each one proves who is calling (an ingest key, Meta's signature, or SignalWire's
signature) before any tenant data is touched, and each finds the tenant through a narrow database function that returns ids only.
"""

import hmac
import json
import logging
import os
from urllib.parse import parse_qs
from xml.sax.saxutils import escape

import psycopg
from fastapi import APIRouter, Body, HTTPException, Request, Response
from northcrest_adapters.meta_graph import MetaConfig, MetaError, fetch_lead, parse_leadgen, valid_meta_signature
from northcrest_adapters.signalwire_sms import MockSms, SignalWireSms, valid_signalwire_signature
from northcrest_core.pilot import PilotCapExceeded
from northcrest_db.intake_store import (
    IntakeStore,
    resolve_lead_key,
    resolve_meta_page,
    resolve_sms_message,
    resolve_sms_number,
)
from northcrest_db.session import tenant_connection
from northcrest_db.team_channel_store import TeamChannelStore
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.intake import digits, meta_fields
from northcrest_sales.intake_service import IntakeService, hash_key
from northcrest_sales.lead_entry import LeadEntry
from northcrest_sales.texting import TextingService
from northcrest_team.channels import TeamInboundSms
from psycopg.rows import dict_row

from northcrest_api.serialize import jsonable

router = APIRouter(tags=["intake"])
MAX_BODY = 64 * 1024


def sms_provider():
    """SignalWire once its keys are set. Until then a mock, and the screens say so."""
    return SignalWireSms.from_env() or MockSms()


def _base_url(request: Request | None = None) -> str:
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return configured or (str(request.base_url).rstrip("/") if request else "")


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _services(conn, request: Request | None = None) -> tuple[IntakeService, TextingService]:
    store = IntakeStore(conn)
    notify = _notifier(conn)
    from northcrest_db.pilot_usage import PilotUsage

    return IntakeService(store, notify), TextingService(store, sms_provider(), base_url=_base_url(request), notify=notify, pilot=PilotUsage(conn))


def _notifier(conn):
    """Push to office phones. Whatever goes wrong, the lead or text that caused it is still saved."""
    from northcrest_api.device_routes import push_service

    service = push_service(conn)

    def notify(title: str, body: str, href: str) -> None:
        try:
            service.notify_office(title, body, href)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("push notification failed")

    return notify


def _guard(call):
    try:
        return call()
    except SalesNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SalesForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SalesRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PilotCapExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


def _run(request: Request, action) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        intake, texting = _services(conn, request)
        result = _guard(lambda: action(user, intake, texting))
    return jsonable(result)


def _record_id(value: str) -> str:
    from uuid import UUID

    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None


# staff: lead sources --------------------------------------------------------------------------------


@router.get("/v1/intake/sources")
def sources(request: Request) -> dict:
    ready = MetaConfig.from_env() is not None
    result = _run(request, lambda user, intake, _t: intake.overview(user.role, ready))
    base = _base_url(request)
    return {**result, "endpoints": {"webhook": f"{base}/v1/webhooks/leads", "meta": f"{base}/v1/webhooks/meta"}}


@router.post("/v1/intake/sources")
def add_source(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, lambda user, intake, _t: intake.create(user.role, body))


@router.post("/v1/intake/sources/{source_id}/rotate")
def rotate_source(source_id: str, request: Request) -> dict:
    checked = _record_id(source_id)
    return _run(request, lambda user, intake, _t: intake.rotate(user.role, checked))


@router.post("/v1/intake/sources/{source_id}/active")
def set_source_active(source_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(source_id)
    return _run(request, lambda user, intake, _t: {"message": intake.set_active(user.role, checked, bool(body.get("active")))})


# staff: add a lead by hand, book a visit ------------------------------------------------------------


def _run_entry(request: Request, action) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        intake, texting = _services(conn, request)
        entry = LeadEntry(intake, IntakeStore(conn))
        result = _guard(lambda: action(user, entry, texting))
    return jsonable(result)


@router.get("/v1/leads/options")
def lead_options(request: Request) -> dict:
    return _run_entry(request, lambda user, entry, _t: entry.options(user.role))


@router.post("/v1/leads")
def add_lead(request: Request, body: dict = Body(...)) -> dict:
    def act(user, entry, texting) -> dict:
        result = entry.add(user.role, body)
        texting.run_due()
        return result

    return _run_entry(request, act)


@router.post("/v1/leads/{lead_id}/visit")
def book_visit(lead_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(lead_id)

    def act(user, entry, texting) -> dict:
        result = entry.book_visit(user.role, checked, body)
        texting.run_due()
        return result

    return _run_entry(request, act)


# staff: texting ----------------------------------------------------------------------------------------


@router.get("/v1/texting/status")
def texting_status(request: Request) -> dict:
    return _run(request, lambda user, _i, texting: texting.status(user.role))


@router.put("/v1/texting/settings")
def texting_settings(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, lambda user, _i, texting: {"message": texting.save_settings(user.role, body), **texting.status(user.role)})


@router.put("/v1/texting/automations/{key}")
def texting_automation(key: str, request: Request, body: dict = Body(...)) -> dict:
    return _run(request, lambda user, _i, texting: {"message": texting.save_automation(user.role, key, body), **texting.status(user.role)})


@router.get("/v1/texting/threads")
def texting_threads(request: Request) -> dict:
    return _run(request, lambda user, _i, texting: texting.threads(user.role))


@router.get("/v1/texting/threads/{contact_id}")
def texting_thread(contact_id: str, request: Request) -> dict:
    checked = _record_id(contact_id)
    return _run(request, lambda user, _i, texting: texting.thread(user.role, checked))


@router.post("/v1/texting/threads/{contact_id}/send")
def texting_send(contact_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(contact_id)
    return _run(request, lambda user, _i, texting: texting.send(user.role, user.user_id, checked, body.get("body")))


@router.post("/v1/texting/run")
def texting_run(request: Request) -> dict:
    return _run(request, lambda user, _i, texting: texting.run_now(user.role))


# public: signed lead webhook -------------------------------------------------------------------------


def _key_from(request: Request) -> str:
    header = request.headers.get("x-intake-key", "").strip()
    bearer = request.headers.get("authorization", "")
    return header or (bearer[7:].strip() if bearer.lower().startswith("bearer ") else "")


async def _json_body(request: Request) -> bytes:
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise HTTPException(status_code=413, detail="That request is too large")
    return raw


@router.post("/v1/webhooks/leads")
async def lead_webhook(request: Request) -> dict:
    key = _key_from(request)
    raw = await _json_body(request)
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_lead_key(lookup, hash_key(key)) if key else None
    if not found:
        raise HTTPException(status_code=401, detail="The intake key is missing or not valid")
    try:
        data = json.loads(raw.decode() or "{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="The body must be JSON") from None
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="The body must be a JSON object")
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        intake, texting = _services(conn, request)
        label = (IntakeStore(conn).source(str(found["source_id"])) or {}).get("label") or "webhook"
        result = intake.ingest(str(found["source_id"]), "webhook", data, str(data.get("source") or label))
        if result["outcome"] == "created":
            texting.run_due()
    if result["outcome"] == "rejected":
        raise HTTPException(status_code=422, detail=result["reason"])
    return {"outcome": result["outcome"], "lead_id": result["lead_id"]}


# public: Meta lead ads ------------------------------------------------------------------------------------


@router.get("/v1/webhooks/meta")
def meta_verify(request: Request) -> Response:
    config = MetaConfig.from_env()
    if config is None:
        raise HTTPException(status_code=503, detail="Meta lead ads are not set up on this server")
    query = request.query_params
    good = query.get("hub.mode") == "subscribe" and hmac.compare_digest(query.get("hub.verify_token", ""), config.verify_token)
    if not good:
        raise HTTPException(status_code=403, detail="The verify token does not match")
    return Response(content=query.get("hub.challenge", ""), media_type="text/plain")


@router.post("/v1/webhooks/meta")
async def meta_webhook(request: Request) -> dict:
    config = MetaConfig.from_env()
    if config is None:
        raise HTTPException(status_code=503, detail="Meta lead ads are not set up on this server")
    raw = await _json_body(request)
    if not valid_meta_signature(config.app_secret, raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(status_code=403, detail="The signature is not valid")
    try:
        payload = json.loads(raw.decode() or "{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="The body must be JSON") from None
    handled = 0
    for item in parse_leadgen(payload if isinstance(payload, dict) else {}):
        handled += _meta_one(config, item, request)
    return {"received": handled}


def _meta_one(config: MetaConfig, item: dict, request: Request) -> int:
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_meta_page(lookup, item["page_id"])
    if not found:
        return 0
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        intake, texting = _services(conn, request)
        store = IntakeStore(conn)
        source_id = str(found["source_id"])
        try:
            lead = fetch_lead(config, item["leadgen_id"])
        except MetaError as exc:
            store.insert_event(source_id, "meta", "rejected", str(exc), None, {"leadgen_id": item["leadgen_id"]})
            return 1
        result = intake.ingest(
            source_id, "meta", meta_fields(lead), "meta", str(lead.get("campaign_name") or lead.get("ad_name") or item["form_id"]), f"meta:{item['leadgen_id']}"
        )
        if result["outcome"] == "created":
            texting.run_due()
    return 1


# public: SignalWire ---------------------------------------------------------------------------------------------


def _twiml(message: str | None) -> Response:
    inner = f"<Message>{escape(message)}</Message>" if message else ""
    return Response(content=f'<?xml version="1.0" encoding="UTF-8"?><Response>{inner}</Response>', media_type="application/xml")


async def _provider_params(request: Request, path: str) -> dict[str, str]:
    token = os.environ.get("SIGNALWIRE_SIGNING_KEY", "").strip()
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not token or not base:
        raise HTTPException(status_code=503, detail="SignalWire webhooks are not set up on this server")
    raw = await _json_body(request)
    params = {key: values[0] for key, values in parse_qs(raw.decode(), keep_blank_values=True).items()}
    if not valid_signalwire_signature(token, f"{base}{path}", params, request.headers.get("x-signalwire-signature", "")):
        raise HTTPException(status_code=403, detail="The signature is not valid")
    return params


@router.post("/v1/webhooks/signalwire/sms")
async def signalwire_incoming(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/sms")
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_sms_number(lookup, digits(params.get("To")))
    if not found:
        return _twiml(None)
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        if TeamInboundSms(TeamChannelStore(conn)).accept(params.get("From", ""), params.get("Body", "")):
            return _twiml(None)
        _i, texting = _services(conn, request)
        reply = texting.receive(params.get("From", ""), params.get("Body", ""), params.get("MessageSid", ""))
    return _twiml(reply)


@router.post("/v1/webhooks/signalwire/status")
async def signalwire_status(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/status")
    sid = params.get("MessageSid", "")
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_sms_message(lookup, sid)
    if found:
        with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
            _i, texting = _services(conn, request)
            texting.delivery_update(sid, params.get("MessageStatus", ""), params.get("ErrorCode", ""))
    return Response(status_code=204)
