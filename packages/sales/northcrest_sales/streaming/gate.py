"""Decide whether this call uses the media stream, and build the TwiML that opens it."""

from __future__ import annotations

import os
from xml.sax.saxutils import escape

from northcrest_sales.streaming.token import StreamSetupError, sign_stream_token

STREAM_PATH = "/v1/webhooks/signalwire/voice/stream"
_ON = {"1", "true", "yes", "on"}


def streaming_ready() -> bool:
    """On only when the flag, the model key, the public URL, and the signing key are all set."""
    flag = os.environ.get("VOICE_STREAMING_ENABLED", "").strip().lower()
    if flag not in _ON:
        return False
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        return False
    if not os.environ.get("PUBLIC_BASE_URL", "").strip():
        return False
    if not os.environ.get("SIGNALWIRE_SIGNING_KEY", "").strip():
        return False
    return True


def stream_url(base: str | None = None) -> str:
    root = (base if base is not None else os.environ.get("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    if root.startswith("https://"):
        scheme, host = "wss", root.removeprefix("https://")
    elif root.startswith("http://"):
        scheme, host = "ws", root.removeprefix("http://")
    else:
        raise StreamSetupError("PUBLIC_BASE_URL must start with http:// or https://")
    if not host or "/" in host:
        raise StreamSetupError("PUBLIC_BASE_URL is not a host")
    return f"{scheme}://{host}{STREAM_PATH}"


def connect_response(call_sid: str, tenant_id: str, from_number: str, to_number: str, after_hours: bool) -> str:
    """TwiML for the stream, or an empty string when the call should stay on the script."""
    if not streaming_ready() or not call_sid or not tenant_id:
        return ""
    try:
        url = stream_url()
        token = sign_stream_token(
            os.environ.get("SIGNALWIRE_SIGNING_KEY", "").strip(),
            call_sid,
            tenant_id,
            from_number,
            to_number,
            after_hours,
        )
    except StreamSetupError:
        return ""
    return _xml(url, token)


def _xml(url: str, token: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Response><Connect><Stream url="{escape(url)}">'
        f'<Parameter name="token" value="{escape(token)}"/>'
        "</Stream></Connect></Response>"
    )
