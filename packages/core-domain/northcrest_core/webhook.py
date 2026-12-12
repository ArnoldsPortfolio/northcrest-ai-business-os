"""HMAC verification for inbound webhooks. Uses the raw body bytes."""

import hashlib
import hmac
from datetime import datetime


def sign_body(secret: str, timestamp: str, body: bytes) -> str:
    message = timestamp.encode() + b"." + body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_signature(
    *,
    secret: str,
    timestamp: str,
    body: bytes,
    signature: str,
    now: datetime,
    window_seconds: int = 300,
) -> bool:
    if not timestamp.isdigit():
        return False
    skew = abs(int(now.timestamp()) - int(timestamp))
    if skew > window_seconds:
        return False
    expected = sign_body(secret, timestamp, body)
    return hmac.compare_digest(expected, signature)
