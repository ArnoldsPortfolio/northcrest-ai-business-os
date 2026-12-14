"""Staff session cookie. The tenant id inside it comes from the user row."""

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from northcrest_tenancy.binding import TrustedTenant, bind_staff


@dataclass(frozen=True)
class Settings:
    env: str
    session_secret: str
    database_url: str
    migrate_url: str
    platform_url: str
    hosting: str
    demo_password: str


def load_settings() -> Settings:
    env = os.environ.get("NORTHCREST_ENV", "local")
    secret = os.environ.get("SESSION_SECRET", "")
    if not secret and env == "local":
        secret = "local-dev-only-change-me"
    if not secret:
        raise RuntimeError("SESSION_SECRET is required")
    return Settings(
        env=env,
        session_secret=secret,
        database_url=os.environ["DATABASE_URL"],
        migrate_url=os.environ.get("DATABASE_URL_MIGRATE", os.environ["DATABASE_URL"]),
        platform_url=os.environ.get(
            "DATABASE_URL_PLATFORM",
            "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest",
        ),
        hosting=os.environ.get("HOSTING_TARGET", "budget_vm"),
        demo_password=os.environ.get("DEMO_PASSWORD", "summit-peak-demo"),
    )


def issue_token(trusted: TrustedTenant, secret: str, ttl_seconds: int = 60 * 60 * 12) -> str:
    payload = {
        "user_id": trusted.user_id,
        "tenant_id": trusted.tenant_id,
        "role": trusted.role,
        "full_name": trusted.full_name,
        "exp": int(time.time()) + ttl_seconds,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def read_token(token: str, secret: str) -> TrustedTenant | None:
    if "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode()))
    except (json.JSONDecodeError, ValueError):
        return None
    if int(payload.get("exp") or 0) < int(time.time()):
        return None
    return bind_staff(
        tenant_id=str(payload["tenant_id"]),
        user_id=str(payload["user_id"]),
        role=str(payload["role"]),
        full_name=str(payload.get("full_name") or ""),
    )
