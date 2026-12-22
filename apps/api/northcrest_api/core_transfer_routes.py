"""Conversation-core transfer webhooks. Off unless RECEPTIONIST_LIVE_TRANSFER=1.

Live Gather paths in voice_routes.py are unchanged.
"""

from datetime import datetime, timezone

import psycopg
from fastapi import APIRouter, Request, Response
from northcrest_db.intake_store import resolve_sms_number
from northcrest_db.session import tenant_connection
from northcrest_db.transfer_store import TransferStore
from northcrest_db.voice_store import VoiceStore
from northcrest_sales.intake import digits
from northcrest_sales.receptionist.live_transfer import LiveTransfer, LiveTransferSettings, live_transfer_enabled
from northcrest_sales.receptionist.transfer import CALLBACK_LINE, EMERGENCY_FOLLOW_UP_LINE, FOLLOW_UP_LINE
from northcrest_sales.voice import is_open
from psycopg.rows import dict_row

from northcrest_api.intake_routes import _dsn, _provider_params

router = APIRouter(tags=["voice-core-transfer"])
HANGUP = '<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>'
EMPTY = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


def _xml(body: str) -> Response:
    return Response(content=body, media_type="application/xml")


def _say_hangup(line: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Say>{line}</Say><Hangup/></Response>'


def unanswered_line(result: dict) -> str:
    """Choose the line spoken after nobody accepted the transfer.

    Args:
        result: Structured dial result with saved and reason.

    Returns:
        The saved-callback line, the emergency follow-up, or the ordinary follow-up.
    """
    if result.get("saved"):
        return CALLBACK_LINE
    if str(result.get("reason") or "").strip().lower() == "emergency":
        return EMERGENCY_FOLLOW_UP_LINE
    return FOLLOW_UP_LINE


def _tenant_for(params: dict[str, str]) -> str | None:
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_sms_number(lookup, digits(params.get("To")))
    return str(found["tenant_id"]) if found else None


class _RowMessageSink:
    """Marks the transfer row saved. The callback number comes from the call, not the model."""

    def __init__(self, store: TransferStore, call_sid: str, callback_number: str) -> None:
        self._store = store
        self._call_sid = call_sid
        self._callback_number = callback_number

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        """Save the callback on the existing transfer row.

        Args:
            reason: Message reason.
            summary: Code-built summary.
            callback_number: Proposed callback. Empty falls back to the caller id.

        Returns:
            saved true when this company has a row for the call.
        """
        row = self._store.get("", self._call_sid)
        if row is None:
            return {"ok": False, "saved": False}
        number = callback_number or self._callback_number
        self._store.advance("", self._call_sid, row.status, callback_number=number, saved=True)
        return {"ok": True, "saved": True, "reason": reason, "summary": summary, "callback_number": number}


def _live(conn, tenant_id: str, call_sid: str, caller: str) -> LiveTransfer:
    voice = VoiceStore(conn)
    settings = voice.settings()
    tenant = voice.tenant()
    open_now = is_open(datetime.now(timezone.utc), tenant["timezone"], settings)
    live_settings = LiveTransferSettings(
        tenant_id=tenant_id,
        call_sid=call_sid,
        transfer_number=str(settings.get("transfer_number") or ""),
        office_open=open_now,
        timezone=str(tenant.get("timezone") or "America/Los_Angeles"),
        enabled=live_transfer_enabled(),
    )
    store = TransferStore(conn)
    return LiveTransfer(live_settings, store=store, messages=_RowMessageSink(store, call_sid, caller))


@router.post("/v1/webhooks/signalwire/voice/core-transfer/whisper")
async def core_transfer_whisper(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/voice/core-transfer/whisper")
    if not live_transfer_enabled():
        return _xml(HANGUP)
    tenant = _tenant_for(params)
    if tenant is None:
        return _xml(HANGUP)
    with tenant_connection(_dsn(), tenant) as conn:
        live = _live(conn, tenant, params.get("CallSid", ""), params.get("From", ""))
        return _xml(live.whisper_twiml())


@router.post("/v1/webhooks/signalwire/voice/core-transfer/accept")
async def core_transfer_accept(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/voice/core-transfer/accept")
    if not live_transfer_enabled():
        return _xml(HANGUP)
    tenant = _tenant_for(params)
    if tenant is None:
        return _xml(HANGUP)
    with tenant_connection(_dsn(), tenant) as conn:
        result = _live(conn, tenant, params.get("CallSid", ""), params.get("From", "")).accept(params.get("Digits", ""))
    if result.get("answered"):
        return _xml(EMPTY)
    return _xml(HANGUP)


@router.post("/v1/webhooks/signalwire/voice/core-transfer/dial")
async def core_transfer_dial(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/voice/core-transfer/dial")
    if not live_transfer_enabled():
        return _xml(HANGUP)
    tenant = _tenant_for(params)
    if tenant is None:
        return _xml(HANGUP)
    with tenant_connection(_dsn(), tenant) as conn:
        result = _live(conn, tenant, params.get("CallSid", ""), params.get("From", "")).dial_result(params.get("DialCallStatus", ""))
    if result.get("answered"):
        return _xml(HANGUP)
    return _xml(_say_hangup(unanswered_line(result)))


@router.post("/v1/webhooks/signalwire/voice/core-transfer/status")
async def core_transfer_status(request: Request) -> Response:
    params = await _provider_params(request, "/v1/webhooks/signalwire/voice/core-transfer/status")
    if not live_transfer_enabled():
        return Response(status_code=204)
    tenant = _tenant_for(params)
    if tenant is None:
        return Response(status_code=204)
    ended = str(params.get("CallStatus") or "") in {"completed", "busy", "failed", "no-answer", "canceled"}
    if ended:
        with tenant_connection(_dsn(), tenant) as conn:
            _live(conn, tenant, params.get("CallSid", ""), params.get("From", "")).caller_hangup()
    return Response(status_code=204)
