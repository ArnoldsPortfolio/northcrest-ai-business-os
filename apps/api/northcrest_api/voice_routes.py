"""Phone receptionist HTTP. Staff routes use the session cookie. SignalWire's calls are public and must carry SignalWire's signature."""

import psycopg
from fastapi import APIRouter, Body, HTTPException, Request, Response
from northcrest_adapters.signalwire_sms import SignalWireSms
from northcrest_db.intake_store import IntakeStore, resolve_sms_number
from northcrest_db.session import tenant_connection
from northcrest_db.voice_booking_store import VoiceBookingStore
from northcrest_db.voice_store import VoiceStore
from northcrest_sales.errors import SalesForbidden, SalesRejected
from northcrest_sales.intake import digits
from northcrest_sales.intake_service import IntakeService
from northcrest_sales.voice import VoiceService
from northcrest_sales.voice_agent import ReceptionistAgent, receptionist_model_from_env
from northcrest_sales.voice_booking import VoiceBooking
from psycopg.rows import dict_row

from northcrest_api.intake_routes import _base_url, _dsn, _notifier, _provider_params
from northcrest_api.receptionist_voice import shared_speech
from northcrest_api.serialize import jsonable

router = APIRouter(tags=["voice"])
HANGUP = '<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>'


def _service(conn) -> VoiceService:
    from northcrest_db.pilot_usage import PilotUsage

    notify = _notifier(conn)
    intake = IntakeService(IntakeStore(conn), notify)
    booking = VoiceBooking(VoiceBookingStore(conn))
    model = receptionist_model_from_env()
    agent = ReceptionistAgent(model) if model is not None else None
    return VoiceService(
        VoiceStore(conn),
        intake,
        notify,
        speak=shared_speech().markup,
        booking=booking,
        agent=agent,
        minutes=PilotUsage(conn),
    )


def _xml(body: str) -> Response:
    return Response(content=body, media_type="application/xml")


def _staff(request: Request, action) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            return jsonable(action(user, _service(conn)))
    except SalesForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SalesRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/v1/voice/status")
def voice_status(request: Request) -> dict:
    ready = SignalWireSms.from_env() is not None
    result = _staff(request, lambda user, svc: svc.overview(user.role, ready))
    base = _base_url(request)
    return {**result, "endpoints": {"voice": f"{base}/v1/webhooks/signalwire/voice", "status": f"{base}/v1/webhooks/signalwire/voice/status"}}


@router.put("/v1/voice/settings")
def voice_settings(request: Request, body: dict = Body(...)) -> dict:
    return _staff(request, lambda user, svc: {"message": svc.save_settings(user.role, body)})


def _tenant_for(params: dict[str, str]) -> str | None:
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_sms_number(lookup, digits(params.get("To")))
    return str(found["tenant_id"]) if found else None


async def _call(request: Request, path: str, handler) -> Response:
    params = await _provider_params(request, path)
    tenant = _tenant_for(params)
    if tenant is None:
        return _xml(HANGUP)
    with tenant_connection(_dsn(), tenant) as conn:
        return _xml(handler(_service(conn), params))


@router.post("/v1/webhooks/signalwire/voice")
async def voice_answer(request: Request) -> Response:
    return await _call(request, "/v1/webhooks/signalwire/voice", lambda svc, p: svc.answer(p.get("CallSid", ""), p.get("From", ""), p.get("To", "")))


@router.post("/v1/webhooks/signalwire/voice/turn")
async def voice_turn(request: Request) -> Response:
    return await _call(request, "/v1/webhooks/signalwire/voice/turn", lambda svc, p: svc.turn(p.get("CallSid", ""), p.get("SpeechResult", "")))


@router.post("/v1/webhooks/signalwire/voice/dial")
async def voice_dial(request: Request) -> Response:
    return await _call(request, "/v1/webhooks/signalwire/voice/dial", lambda svc, p: svc.dial_result(p.get("CallSid", ""), p.get("DialCallStatus", "")))


@router.get("/v1/webhooks/signalwire/voice/audio/{token}")
def voice_audio(token: str) -> Response:
    """SignalWire fetches this while it plays a line. The token is the only credential."""
    spoken = shared_speech().audio(token)
    headers = {"cache-control": "private, no-store"}
    return Response(content=spoken.body, status_code=spoken.status, media_type=spoken.media_type, headers=headers)


@router.post("/v1/webhooks/signalwire/voice/status")
async def voice_ended(request: Request) -> Response:
    def done(svc: VoiceService, p: dict[str, str]) -> str:
        svc.ended(p.get("CallSid", ""), int(p.get("CallDuration") or 0))
        return HANGUP

    await _call(request, "/v1/webhooks/signalwire/voice/status", done)
    return Response(status_code=204)
