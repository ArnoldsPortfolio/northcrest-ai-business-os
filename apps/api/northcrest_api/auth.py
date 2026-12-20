"""Staff session cookie. The tenant id inside it comes from the user row."""

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from fastapi import Request, Response
from northcrest_tenancy.binding import TrustedTenant, bind_staff

from northcrest_api.platform_db import platform_database_url

SESSION_COOKIE = "nc_session"


@dataclass(frozen=True)
class Settings:
    env: str
    session_secret: str
    database_url: str
    migrate_url: str
    platform_url: str
    hosting: str
    demo_password: str


@dataclass(frozen=True)
class StaffSession:
    trusted: TrustedTenant
    session_version: int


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
        platform_url=platform_database_url(env, os.environ),
        hosting=os.environ.get("HOSTING_TARGET", "budget_vm"),
        demo_password=os.environ.get("DEMO_PASSWORD", "summit-peak-demo"),
    )


def issue_token(trusted: TrustedTenant, secret: str, ttl_seconds: int = 60 * 60 * 12, session_version: int = 1) -> str:
    payload = {
        "user_id": trusted.user_id,
        "tenant_id": trusted.tenant_id,
        "role": trusted.role,
        "full_name": trusted.full_name,
        "sv": int(session_version),
        "exp": int(time.time()) + ttl_seconds,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def read_token(token: str, secret: str) -> TrustedTenant | None:
    session = read_session(token, secret)
    return None if session is None else session.trusted


def read_session(token: str, secret: str) -> StaffSession | None:
    payload = _payload(token, secret)
    if payload is None:
        return None
    trusted = bind_staff(
        tenant_id=str(payload["tenant_id"]),
        user_id=str(payload["user_id"]),
        role=str(payload["role"]),
        full_name=str(payload.get("full_name") or ""),
    )
    return StaffSession(trusted=trusted, session_version=int(payload.get("sv") or 1))


def request_is_https(request: Request) -> bool:
    forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if forwarded == "https":
        return True
    return request.url.scheme == "https"


def cookie_secure(request: Request) -> bool:
    if os.environ.get("NORTHCREST_ENV", "local") == "production":
        return True
    return request_is_https(request)


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        path="/",
        secure=cookie_secure(request),
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=cookie_secure(request),
    )


def _payload(token: str, secret: str) -> dict | None:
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
    return payload
