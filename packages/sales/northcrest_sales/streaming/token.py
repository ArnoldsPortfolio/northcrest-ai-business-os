"""Short-lived token for one SignalWire media stream. The company id is inside the signature."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

TTL_SECONDS = 120
_MAX_TOKEN = 2000


class StreamSetupError(Exception):
    """The stream cannot be offered. The caller falls back to the scripted receptionist."""


@dataclass(frozen=True)
class StreamClaims:
    call_sid: str
    tenant_id: str
    from_number: str
    to_number: str
    after_hours: bool
    exp: int


def sign_stream_token(
    secret: str,
    call_sid: str,
    tenant_id: str,
    from_number: str,
    to_number: str,
    after_hours: bool,
    now: datetime | None = None,
) -> str:
    if not secret or not call_sid or not tenant_id:
        raise StreamSetupError("A stream token needs a signing key, a call, and a company")
    moment = now or datetime.now(timezone.utc)
    payload = {
        "after_hours": bool(after_hours),
        "call_sid": call_sid,
        "exp": int(moment.timestamp()) + TTL_SECONDS,
        "from_number": from_number,
        "tenant_id": tenant_id,
        "to_number": to_number,
    }
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    sig = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_stream_token(secret: str, token: str, now: datetime | None = None) -> StreamClaims | None:
    if not secret or not token or len(token) > _MAX_TOKEN or token.count(".") != 1:
        return None
    body, sig = token.split(".", 1)
    expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    if len(sig) != len(expected) or not hmac.compare_digest(expected, sig):
        return None
    payload = _payload(body)
    if payload is None:
        return None
    moment = now or datetime.now(timezone.utc)
    if int(payload["exp"]) <= int(moment.timestamp()):
        return None
    return StreamClaims(
        call_sid=str(payload["call_sid"]),
        tenant_id=str(payload["tenant_id"]),
        from_number=str(payload["from_number"]),
        to_number=str(payload["to_number"]),
        after_hours=payload["after_hours"],
        exp=int(payload["exp"]),
    )


def claims_for_start(message: dict | None, secret: str | None = None, now: datetime | None = None) -> StreamClaims | None:
    """Trust only the signed token. A call id on the start event must match it."""
    if not message or message.get("event") != "start":
        return None
    start = message.get("start") if isinstance(message.get("start"), dict) else {}
    custom = start.get("customParameters") if isinstance(start.get("customParameters"), dict) else {}
    key = os.environ.get("SIGNALWIRE_SIGNING_KEY", "").strip() if secret is None else secret
    claims = verify_stream_token(key, str(custom.get("token") or ""), now)
    if claims is None:
        return None
    reported = str(start.get("callSid") or "")
    if reported and reported != claims.call_sid:
        return None
    return claims


def signing_key() -> str:
    return os.environ.get("SIGNALWIRE_SIGNING_KEY", "").strip()


def _payload(body: str) -> dict | None:
    try:
        data = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    needed = ("call_sid", "tenant_id", "from_number", "to_number", "after_hours", "exp")
    if any(name not in data for name in needed):
        return None
    if not str(data["call_sid"]) or not str(data["tenant_id"]):
        return None
    if not isinstance(data["after_hours"], bool) or not isinstance(data["exp"], int):
        return None
    return data


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def expires_at(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) + timedelta(seconds=TTL_SECONDS)
