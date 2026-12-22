"""Wire the media stream to this company's database. The route stays thin."""

from __future__ import annotations

import logging

from northcrest_adapters.signalwire_calls import SignalWireCallControl, SignalWireCallError
from northcrest_db.intake_store import IntakeStore
from northcrest_db.session import tenant_connection
from northcrest_db.voice_booking import VoiceBookingStore
from northcrest_db.voice_store import VoiceStore
from northcrest_sales.intake_service import IntakeService
from northcrest_sales.streaming.bridge import serve_media_stream
from northcrest_sales.streaming.instructions import build_instructions
from northcrest_sales.streaming.port import StreamConfig
from northcrest_sales.streaming.token import StreamClaims
from northcrest_sales.streaming.tools import CallerTools
from northcrest_sales.voice import continue_with_gather

from northcrest_api.intake_routes import _dsn, _notifier

logger = logging.getLogger(__name__)
_FALLBACK = "Sorry, one moment. What can we help you with?"
_CLOSED = "Thanks for calling {company}. The office is closed, and this is the automated receptionist."
_OPEN = "Thanks for calling {company}. This is the automated receptionist."


async def serve_voice_stream(websocket) -> None:
    from northcrest_api import voice_routes

    await serve_media_stream(
        websocket,
        voice_routes.build_stream_provider,
        prepare_stream,
        run_caller_tool,
        finish_stream,
        redirect_to_script,
    )


def prepare_stream(claims: StreamClaims) -> StreamConfig:
    with tenant_connection(_dsn(), claims.tenant_id) as conn:
        store = VoiceStore(conn)
        settings = store.settings()
        tenant = store.tenant()
    company = str(tenant.get("name") or "the office")
    greeting = _greeting(company, settings, claims.after_hours)
    text = build_instructions(
        company,
        greeting,
        claims.after_hours,
        bool(settings.get("transfer_number")),
        str(settings.get("emergency_words") or ""),
        claims.from_number,
    )
    return StreamConfig(text)


def run_caller_tool(claims: StreamClaims, name: str, arguments: dict) -> str:
    with tenant_connection(_dsn(), claims.tenant_id) as conn:
        notify = _notifier(conn)
        store = IntakeStore(conn)
        tools = CallerTools(
            VoiceStore(conn),
            VoiceBookingStore(conn),
            IntakeService(store, notify),
            claims,
            notify,
            SignalWireCallControl.from_env(),
            store,
        )
        return tools.dispatch(name, arguments)


def finish_stream(claims: StreamClaims, seconds: int) -> None:
    with tenant_connection(_dsn(), claims.tenant_id) as conn:
        store = VoiceStore(conn)
        call = store.call(claims.call_sid)
        if call is None:
            return
        fields: dict = {"duration_seconds": max(0, int(seconds))}
        if call["outcome"] == "started":
            fields["outcome"] = "abandoned"
        store.update_call(claims.call_sid, **fields)


def _greeting(company: str, settings: dict, after_hours: bool) -> str:
    if after_hours:
        return str(settings.get("after_hours_message") or "") or _CLOSED.format(company=company)
    return str(settings.get("greeting") or "") or _OPEN.format(company=company)


def redirect_to_script(call_sid: str) -> None:
    control = SignalWireCallControl.from_env()
    if control is None:
        return
    try:
        control.redirect(call_sid, continue_with_gather(_FALLBACK))
    except SignalWireCallError:
        logger.exception("SignalWire did not accept the fallback script")
